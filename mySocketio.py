import logging
import os
from typing import Any

from flask import request
from flask_socketio import SocketIO, emit, join_room, leave_room

logger = logging.getLogger(__name__)

NAMESPACE = "/monitoramento"
EVENTO_STATUS_ATUALIZADO = "status_ar_atualizado"

# Eventos em tempo real (enviados apenas a quem tem permissão).
EVENTO_AR_ATUALIZADO = "ar_atualizado"
EVENTO_SALA_ATUALIZADA = "sala_atualizada"

# Rooms: toda conexão autenticada entra em ROOM_AUTENTICADOS; administradores em
# ROOM_ACESSO_TOTAL; supervisores e gerentes em "sala:<id>" de cada sala alcançada.
ROOM_AUTENTICADOS = "autenticados"
ROOM_ACESSO_TOTAL = "acesso_total"

# sid da conexão -> id do usuário autenticado
_usuarios_por_sid: dict[str, int] = {}


def _origens_permitidas():
    valor = os.getenv("SOCKETIO_CORS_ORIGINS", "http://localhost:3000")
    origens = [origem.strip() for origem in valor.split(",") if origem.strip()]
    return origens or ["http://localhost:3000"]


socketio = SocketIO(
    # cors_allowed_origins=_origens_permitidas(),
    cors_allowed_origins="*",
    async_mode="threading",
    logger=False,
    engineio_logger=False,
)


def init_socketio(app):
    """Vincula a instância Socket.IO à aplicação Flask existente."""
    socketio.init_app(app)
    return socketio


def room_sala(sala_id) -> str:
    return f"sala:{sala_id}"


def emitir_atualizacao_ar(sala_id: int, dados: dict[str, Any]) -> None:
    """Envia o novo estado de um ar-condicionado só a quem alcança a sala dele."""
    if sala_id is None:
        # Sem sala conhecida, apenas administradores podem receber.
        destinos = [ROOM_ACESSO_TOTAL]
    else:
        destinos = [ROOM_ACESSO_TOTAL, room_sala(sala_id)]
    # Nunca emitir com lista vazia: o python-socketio trataria como broadcast.
    socketio.emit(EVENTO_AR_ATUALIZADO, dados, to=destinos, namespace=NAMESPACE)


def emitir_atualizacao_sala(dados: dict[str, Any]) -> None:
    """Envia dados agregados da sala (temperatura) a todo usuário autenticado."""
    socketio.emit(EVENTO_SALA_ATUALIZADA, dados, to=ROOM_AUTENTICADOS, namespace=NAMESPACE)


def emitir_status_ar(
    *,
    ar_cadastrado_id: int,
    sala_id: int,
    dados: dict[str, Any],
) -> None:
    """Legado: envia o payload MQTT bruto aos administradores."""
    payload = {
        "ar_cadastrado_id": ar_cadastrado_id,
        "sala_id": sala_id,
        "device": dados.get("device"),
        "state": dados.get("state"),
        "sensors": dados.get("sensors"),
        "diagnostics": dados.get("diagnostics"),
        "statistics": dados.get("statistics"),
        "atuador": dados.get("atuador"),
        "topico": dados.get("topico"),
    }

    socketio.emit(
        EVENTO_STATUS_ATUALIZADO,
        payload,
        to=ROOM_ACESSO_TOTAL,
        namespace=NAMESPACE,
    )

def emitir_status_all_ar(
    *,
    ar_cadastrado_id: int,
    sala_id: int,
    socketIO_sala: str,
    dados: dict[str, Any],
) -> None:
    """Envia ao frontend o novo estado recebido via MQTT."""
    payload = {
        "ar_cadastrado_id": ar_cadastrado_id,
        "sala_id": sala_id,
        "device": dados.get("device"),
        "state": dados.get("state"),
        "sensors": dados.get("sensors"),
        "diagnostics": dados.get("diagnostics"),
        "statistics": dados.get("statistics"),
        "atuador": dados.get("atuador"),
        "topico": dados.get("topico"),
    }

    socketio.emit(
        EVENTO_STATUS_ATUALIZADO,
        payload,
        room=f"sala:{socketIO_sala}",
        namespace=NAMESPACE,
    )


def _usuario_do_token(token):
    """Valida o JWT enviado na conexão e devolve o usuário ativo (ou None)."""
    from flask_jwt_extended import decode_token

    from administracao import repository

    if not token:
        return None
    try:
        identidade = decode_token(token)["sub"]
        usuario = repository.buscar_usuario_por_id(int(identidade))
    except Exception:
        return None
    if usuario is None or not usuario["ativo"]:
        return None
    return usuario


def _usuario_da_conexao():
    from administracao import repository

    usuario_id = _usuarios_por_sid.get(request.sid)
    return repository.buscar_usuario_por_id(usuario_id) if usuario_id else None


@socketio.on("connect", namespace=NAMESPACE)
def ao_conectar(auth=None):
    """Aceita só conexões com JWT válido e inscreve nas rooms permitidas."""
    from autenticacao.permissoes import salas_permitidas

    usuario = _usuario_do_token((auth or {}).get("token"))
    if usuario is None:
        logger.info("Conexão Socket.IO recusada (sem token válido): %s", request.sid)
        return False

    _usuarios_por_sid[request.sid] = usuario["id"]
    join_room(ROOM_AUTENTICADOS)
    salas = salas_permitidas(usuario)
    if salas is None:
        join_room(ROOM_ACESSO_TOTAL)
    else:
        for sala_id in salas:
            join_room(room_sala(sala_id))
    logger.info("Frontend conectado ao Socket.IO: sid=%s usuario=%s", request.sid, usuario["id"])
    return True


@socketio.on("disconnect", namespace=NAMESPACE)
def ao_desconectar(reason=None):
    _usuarios_por_sid.pop(request.sid, None)
    logger.info(
        "Frontend desconectado do Socket.IO: sid=%s motivo=%s",
        request.sid,
        reason,
    )

@socketio.on("inscrever_sala", namespace=NAMESPACE)
def inscrever_sala(dados):
    """Entra na room de uma sala; só permitido para salas que o usuário alcança."""
    from autenticacao.permissoes import pode_acessar_sala

    sala_id = (dados or {}).get("soketIO_sala_id")
    usuario = _usuario_da_conexao()
    try:
        sala_id = int(sala_id)
    except (TypeError, ValueError):
        sala_id = None

    if usuario is None or sala_id is None or not pode_acessar_sala(usuario, sala_id):
        emit("erro_inscricao", {"mensagem": "Inscrição não permitida para esta sala"})
        return

    room = room_sala(sala_id)
    join_room(room)
    emit("inscricao_confirmada", {"tipo": "sala", "sala_id": sala_id, "room": room})

@socketio.on("cancelar_sala", namespace=NAMESPACE)
def cancelar_sala(dados):
    from autenticacao.permissoes import salas_permitidas

    try:
        sala_id = int((dados or {}).get("soketIO_sala_id"))
    except (TypeError, ValueError):
        return
    usuario = _usuario_da_conexao()
    permitidas = salas_permitidas(usuario) if usuario else set()
    # Não sai de uma room que faz parte do alcance fixo do papel.
    if permitidas is not None and sala_id in permitidas:
        return
    leave_room(room_sala(sala_id))
