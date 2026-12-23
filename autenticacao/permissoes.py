"""Decoradores e regras de controle de acesso por papel.

Hierarquia: usuario < supervisor < gerente < administrador.

- usuario: só visualiza o dashboard, sem equipamentos.
- supervisor: vê e controla os equipamentos das salas vinculadas a ele.
- gerente: vê e configura as salas dos prédios vinculados a ele.
- administrador: acesso total.
"""
from functools import wraps

from flask import g, jsonify
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from administracao import repository
from administracao.models import (
    PAPEIS,
    PAPEL_ADMINISTRADOR,
    PAPEL_GERENTE,
    PAPEL_SUPERVISOR,
)


def nivel(papel):
    return PAPEIS.index(papel) if papel in PAPEIS else -1


def tem_papel(usuario, papel_minimo):
    return usuario is not None and nivel(usuario["papel"]) >= nivel(papel_minimo)


def _erro(mensagem, status):
    return jsonify({"status": "erro", "mensagem": mensagem}), status


def _carregar_usuario():
    """Valida o JWT e carrega o usuário do banco (o papel vem sempre do banco)."""
    verify_jwt_in_request()
    identidade = get_jwt_identity()
    try:
        usuario_id = int(identidade)
    except (TypeError, ValueError):
        return None
    usuario = repository.buscar_usuario_por_id(usuario_id)
    if usuario is None or not usuario["ativo"]:
        return None
    g.usuario = usuario
    return usuario


def requer_login(funcao):
    @wraps(funcao)
    def envoltorio(*args, **kwargs):
        if _carregar_usuario() is None:
            return _erro("Usuário inválido ou desativado", 401)
        return funcao(*args, **kwargs)
    return envoltorio


def requer_papel(papel_minimo):
    def decorador(funcao):
        @wraps(funcao)
        def envoltorio(*args, **kwargs):
            usuario = _carregar_usuario()
            if usuario is None:
                return _erro("Usuário inválido ou desativado", 401)
            if not tem_papel(usuario, papel_minimo):
                return _erro("Permissão insuficiente", 403)
            return funcao(*args, **kwargs)
        return envoltorio
    return decorador


def usuario_atual():
    return getattr(g, "usuario", None)


def salas_permitidas(usuario):
    """Salas cujos equipamentos o usuário pode ver e controlar.

    Retorna None quando o acesso é irrestrito (administrador).
    """
    if usuario is None:
        return set()
    papel = usuario["papel"]
    if papel == PAPEL_ADMINISTRADOR:
        return None
    if papel == PAPEL_GERENTE:
        predios = repository.listar_predios_do_gerente(usuario["id"])
        return set(repository.listar_salas_dos_predios(predios))
    if papel == PAPEL_SUPERVISOR:
        return set(repository.listar_salas_do_supervisor(usuario["id"]))
    return set()


def predios_permitidos(usuario):
    """Prédios que o usuário pode configurar (None = todos)."""
    if usuario is None:
        return set()
    if usuario["papel"] == PAPEL_ADMINISTRADOR:
        return None
    if usuario["papel"] == PAPEL_GERENTE:
        return set(repository.listar_predios_do_gerente(usuario["id"]))
    return set()


def pode_acessar_sala(usuario, sala_id):
    permitidas = salas_permitidas(usuario)
    return permitidas is None or sala_id in permitidas


def pode_configurar_predio(usuario, predio_id):
    permitidos = predios_permitidos(usuario)
    return permitidos is None or predio_id in permitidos
