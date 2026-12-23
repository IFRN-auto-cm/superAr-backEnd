import redisAccess


class RedisFalso:
    def __init__(self, estado):
        self.estado = estado

    def hgetall(self, _chave):
        return dict(self.estado)

    def exists(self, _chave):
        return 1


def test_valor_sem_leitura_do_firmware_vira_none(monkeypatch):
    monkeypatch.setattr(redisAccess, "redis_client", RedisFalso({
        "power": "0", "sala_id": "1", "ar_cadastrado_id": "2",
        "temperatura_medida": "25.5", "temperatura_setpoint": "-999",
    }))
    estado = redisAccess.consultar_estado_dispositivo(2)
    assert estado["temperatura_setpoint"] is None
    assert estado["temperatura_medida"] == 25.5
    assert estado["online"] is True and estado["power"] is False
