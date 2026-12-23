import os
from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from mySocketio import init_socketio, socketio

load_dotenv()


def _configurar_erros_jwt(jwt):
    def resposta(mensagem):
        return jsonify({"status": "erro", "mensagem": mensagem}), 401

    jwt.unauthorized_loader(lambda _motivo: resposta("Autenticação necessária"))
    jwt.invalid_token_loader(lambda _motivo: resposta("Token inválido"))
    jwt.expired_token_loader(lambda _cabecalho, _dados: resposta("Sessão expirada"))
    jwt.revoked_token_loader(lambda _cabecalho, _dados: resposta("Token revogado"))


def create_app():
    app = Flask(__name__)
    CORS(app)
    from autenticacao.config import configurar_jwt
    configurar_jwt(app)
    _configurar_erros_jwt(JWTManager(app))
    init_socketio(app)
    from comandos.routes import bp as comandos_bp
    from modelos_marcas.routes import bp as modelos_marcas_bp
    from ar_condicionado.routes import bp as ar_condicionado_bp
    from salas.routes import bp as salas_bp
    from monitoramento.routes import bp as monitoramento_bp
    from autenticacao.routes import bp as autenticacao_bp
    from administracao.routes import bp as administracao_bp
    for blueprint in (comandos_bp, modelos_marcas_bp, ar_condicionado_bp, salas_bp,
                      monitoramento_bp, autenticacao_bp, administracao_bp):
        app.register_blueprint(blueprint)
    return app

app = create_app()

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000,
                 debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
