# superAr — backend

API Flask (SQLAlchemy + Alembic, Socket.IO) do supervisório de condicionadores de ar.

## Comandos

```sh
# subir o ambiente de desenvolvimento (na raiz do projeto)
docker compose -f docker-compose.dev.yml up -d

# migrações (já rodam automaticamente ao iniciar o container)
docker exec superar-api-1 alembic upgrade head

# testes (SQLite em memória; SUAP, MQTT e Redis simulados)
docker exec superar-api-1 sh -c "pip install -r requirements-dev.txt && python -m pytest -q tests"

# criar usuário local de teste (só faz login com AUTH_MODO_DESENVOLVIMENTO=true)
docker exec -it superar-api-1 flask --app api usuarios criar-local <matricula> "<nome>" --papel administrador
```

## Autenticação

Login por matrícula e senha do SUAP; a API devolve um JWT (`Authorization: Bearer <token>`).

- No primeiro login pelo SUAP o usuário é cadastrado automaticamente com o papel `usuario`.
  Nos logins seguintes nome, e-mail, foto e vínculo são atualizados e o papel é mantido.
- Integração com o SUAP ([documentação](https://suap.ifrn.edu.br/api/docs/), esquema em
  `/api/openapi.json`): `POST /api/token/pair` com `{username, password}` devolve `access`;
  com `Authorization: Bearer <access>` a API lê `GET /api/rh/eu/` (nome usual, e-mail, foto,
  tipo de usuário) e `GET /api/rh/meus-vinculos/` (tipo do vínculo e categoria do servidor,
  usados para classificar em discente, docente ou TAE). A matrícula gravada é a usada no login.
- Pesquisa de pessoas para cadastro (`GET /admin/suap/pessoas`): nome → `GET /api/rh/servidores/?nome=`;
  matrícula → `/api/rh/servidores/?matricula=` e `/api/ensino/aluno-resumido/?matricula=`
  (o SUAP não oferece busca de alunos por nome). A consulta usa o token SUAP do próprio
  administrador, guardado cifrado no Redis ao entrar pelo SUAP, pela duração da sessão e renovado
  com o refresh token quando expira. Sem esse token, usa a conta de serviço
  `SUAP_SERVICO_USUARIO`/`SUAP_SERVICO_SENHA`, se configurada; caso contrário responde 409 pedindo
  novo login pelo SUAP. Permissão negada pelo SUAP → 403; falha do SUAP → 502.
- O papel é lido do banco a cada requisição: uma mudança de papel vale na hora, sem novo login.
- Variáveis (arquivo `.env` da raiz, veja `example.env`):

| Variável | Uso |
| --- | --- |
| `JWT_SECRET_KEY` | chave de assinatura do JWT (obrigatória fora do modo desenvolvimento) |
| `JWT_EXPIRACAO_MINUTOS` | validade do token (padrão 480) |
| `AUTH_MODO_DESENVOLVIMENTO` | `true` libera login de usuários locais de teste (senha com hash no banco) |
| `AUTH_DEV_SUAP_SEM_SENHA` | com o modo desenvolvimento, usuário já cadastrado pelo SUAP entra só com a matrícula |
| `SUAP_URL`, `SUAP_TOKEN_PATH`, `SUAP_EU_PATH`, `SUAP_VINCULOS_PATH` | endereços da API do SUAP |

## Papéis

| Papel | Pode |
| --- | --- |
| `usuario` | ver o dashboard **sem** os equipamentos |
| `supervisor` | ver e comandar os equipamentos das salas vinculadas a ele |
| `gerente` | ver, comandar e editar equipamentos das salas dos prédios vinculados; cadastrar salas nesses prédios; cadastrar marcas/modelos e sinais de comandos |
| `administrador` | tudo: papéis, vínculos, novos comandos, novos equipamentos, prédios, logs |

Toda alteração feita por um usuário (login, cadastro, mudança de papel/vínculo, comando enviado,
cadastro/edição de equipamentos, comandos, marcas/modelos e salas) é gravada na tabela `logs`.

## Endpoints novos

Erros seguem `{"status": "erro", "mensagem": "..."}` com 400 (dados inválidos), 401 (sem token / token
inválido / credenciais), 403 (sem permissão), 404, 409 (conflito) e 502 (SUAP indisponível).

| Método e rota | Papel | Corpo / parâmetros | Resposta |
| --- | --- | --- | --- |
| `POST /auth/login` | — | `{matricula, senha}` | `{token, usuario}` |
| `GET /auth/me` | logado | — | `{usuario}` com `salas`/`predios` alcançados (`null` = todos) |
| `GET /auth/config` | — | — | `{modo_desenvolvimento, login_suap_sem_senha}` |
| `GET /admin/opcoes` | administrador | — | papéis, vínculos e tipos de log |
| `GET /admin/usuarios` | administrador | `?busca=&papel=&vinculo=` | lista com `salas` e `predios` de cada usuário |
| `GET /admin/suap/pessoas` | administrador | `?termo=` (mín. 3 caracteres) | `{dados: [{matricula, nome, email, foto_url, vinculo, campus, descricao, ja_cadastrado}], avisos}` |
| `POST /admin/usuarios` | administrador | `{matricula, nome, papel?, vinculo?, email?, foto_url? (https), via_suap?}` | `201 {dados: id}` |
| `PUT /admin/usuarios/<id>` | administrador | `{papel?, ativo?, vinculo?}` | usuário atualizado |
| `PUT /admin/usuarios/<id>/salas` | administrador | `{sala_ids: []}` | salas supervisionadas |
| `PUT /admin/usuarios/<id>/predios` | administrador | `{predio_ids: []}` | prédios gerenciados |
| `GET /admin/predios` | gerente | — | prédios (o gerente vê só os seus) |
| `POST /admin/predios` | administrador | `{nome}` | `201 {dados: id}` |
| `GET /admin/salas` | administrador | — | salas com prédio |
| `GET /admin/logs` | administrador | `?busca=&tipo=&inicio=&fim=&pagina=&limite=` (datas ISO) | `{dados, total, pagina, limite}` |

## Endpoints existentes que passaram a exigir login

| Rota | Papel mínimo |
| --- | --- |
| `GET /salas`, `/salas/<id>`, `/salas/codigo/..`, `/salas/dashboard/..` | logado; `condicionadoresAr` vem vazio nas salas fora do alcance e cada sala traz `pode_controlar` |
| `POST /salas` | gerente (no próprio prédio) |
| `GET /status-ar/<id>`, `GET /status-all-ar` | logado, filtrado pelo alcance |
| `POST /ar-cadastrados/<id>/enviar-comando` | supervisor (sala alcançada); corpo `{comando_nome, temperatura_referencia?}`. Após publicar no MQTT grava o setpoint em `ar_cadastrados.temperatura_referencia`: o de `ligar <temp>` ou, em `desligar`, o `temperatura_referencia` opcional (16 a 30; fora disso, `400`) |
| `GET /ar-cadastrados` | supervisor (filtrado) |
| `POST /ar-cadastrados/<id>`, `GET /getEditFomrArData/<id>` | gerente (sala alcançada) |
| `POST /ar-cadastrados`, `GET /getAddFomrArData` | administrador |
| `GET /comandos` | gerente |
| `POST /comandos`, `DELETE /comandos/<id>` | administrador |
| rotas de `/modelos-marcas*`, `/edite-modelos-marcas`, `/updateModelosComando` | gerente |
| `GET /teste-socket` | administrador |

As rotas internas `/internal/mqtt/*`, usadas pelo `mqtt-service`, não mudaram.

## Tempo real (Socket.IO)

Namespace `/monitoramento` (pelo proxy HTTPS: caminho `/socket.io/`). A conexão exige o JWT:
`io("/monitoramento", { auth: { token } })`; sem token válido ela é recusada. Ao conectar, o
backend inscreve a conexão nas rooms permitidas pelo papel: `autenticados` (todos),
`acesso_total` (administrador) e `sala:<id>` (salas do supervisor ou dos prédios do gerente).
Mudanças de papel ou de vínculo valem na próxima conexão (o frontend reconecta ao recarregar o
usuário ou ao entrar de novo).

Quando o `mqtt-service` chama `POST /internal/mqtt/status` ou `POST /internal/mqtt/availability`,
o backend atualiza o Redis (o banco não é alterado) e emite:

| Evento | Para quem | Conteúdo |
| --- | --- | --- |
| `ar_atualizado` | `acesso_total` e `sala:<id>` da sala do aparelho | mesmo formato de `condicionadoresAr` em `GET /salas` (`id`, `nome`, `status` online/offline, `estado` ligado/desligado/desconhecido, `temperatura_medida`, `temperatura_ajuste`, `marca`, `modelo`, `atuador`) + `sala_id`, `codDashboardSala`, `origem` (`status` ou `availability`) |
| `sala_atualizada` | `autenticados` | `{sala_id, codDashboardSala, temperatura}` (média dos aparelhos online) |

O evento antigo `status_ar_atualizado` (payload MQTT bruto) não é mais enviado a todos.
`inscrever_sala` só aceita salas que o usuário alcança.
