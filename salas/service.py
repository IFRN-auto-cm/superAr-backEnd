from administracao import repository as administracao_repository

from . import repository
import redisAccess
import math


def _temperatura_valida(valor):
    if valor is None:
        return None
    try:
        temperatura = float(valor)
    except (TypeError, ValueError):
        return None
    return temperatura if math.isfinite(temperatura) else None


def _adicionar_dados_dashboard(sala):
    ares = sala.pop("ar_condicionados", [])
    condicionadores = []
    temperaturas = []

    for ar in ares:
        estado = redisAccess.consultar_estado_dispositivo(ar["id"])
        online = bool(estado and estado.get("online"))
        temperatura_medida = _temperatura_valida(
            estado.get("temperatura_medida") if estado else None
        )
        temperatura_ajuste = _temperatura_valida(
            estado.get("temperatura_setpoint") if estado else None
        )
        if temperatura_ajuste is None:
            temperatura_ajuste = _temperatura_valida(
                ar.get("temperatura_referencia")
            )

        condicionadores.append(
            {
                "id": ar["id"],
                "nome": ar.get("nome_ar"),
                "status": "online" if online else "offline",
                "marca": ar.get("marca"),
                "modelo": ar.get("modelo"),
                "atuador": ar.get("atuador"),
                "temperatura_medida": temperatura_medida,
                "estado": (
                    "ligado"
                    if estado and estado.get("power") is True
                    else "desligado"
                    if estado and estado.get("power") is False
                    else "desconhecido"
                ),
                "temperatura_ajuste": temperatura_ajuste,
            }
        )
        if online and temperatura_medida is not None:
            temperaturas.append(temperatura_medida)

    sala["condicionadoresAr"] = condicionadores
    sala["temperatura"] = (
        round(sum(temperaturas) / len(temperaturas), 2)
        if temperaturas
        else None
    )
    return sala


def _aplicar_escopo(sala, salas_permitidas):
    """Esconde os equipamentos das salas fora do alcance do usuário.

    salas_permitidas None significa acesso a todas as salas.
    """
    pode_controlar = salas_permitidas is None or sala["id"] in salas_permitidas
    sala["pode_controlar"] = pode_controlar
    if not pode_controlar:
        sala["condicionadoresAr"] = []
    return sala


def inserir_sala(data, pode_configurar_predio=None):
    if not isinstance(data, dict):
        raise ValueError("Dados da sala são obrigatórios")
    nome = data.get("nome")
    if not nome:
        raise ValueError("nome é obrigatório")

    predio = (data.get("predio") or "").strip() or None
    predio_id = (
        administracao_repository.buscar_predio_id_por_nome(predio) if predio else None
    )
    if pode_configurar_predio is not None and not pode_configurar_predio(predio_id):
        raise PermissionError("Sem permissão para cadastrar salas neste prédio")
    if predio and predio_id is None:
        predio_id = administracao_repository.obter_ou_criar_predio(predio)

    return repository.inserir_sala(
        nome=nome,
        predio=predio,
        predio_id=predio_id,
        codigo=data.get("codigo"),
        cod_dashboard_sala=data.get("codDashboardSala"),
    )


def lista_salas(salas_permitidas=None):
    try:
        resultado = repository.lista_salas_dashboard()
        return {
            "status": "ok",
            "dados": [
                _aplicar_escopo(_adicionar_dados_dashboard(sala), salas_permitidas)
                for sala in resultado
            ],
        }
    except Exception as erro:
        return {"status": "erro", "mensagem": str(erro)}


def lista_salas_basicas():
    try:
        return {"status": "ok", "dados": repository.lista_salas()}
    except Exception as erro:
        return {"status": "erro", "mensagem": str(erro)}


def obter_sala(sala_id=None, codigo=None, cod_dashboard_sala=None,
               salas_permitidas=None):
    sala = repository.obter_sala(
        sala_id=sala_id,
        codigo=codigo,
        cod_dashboard_sala=cod_dashboard_sala,
    )
    if sala is not None:
        sala = _aplicar_escopo(_adicionar_dados_dashboard(sala), salas_permitidas)
    return sala
