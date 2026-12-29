"""在项目根目录执行 python -m backend.app。"""
import argparse
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from .database import make_engine, mysql_url, schema
from .routes import api
from .trips import CITY_FILES, trips
from .studio import studio
from .cross_trips import cross
from .spot_studio import spot_studio
from .dashboard import dashboard
from .explore import Catalog, explore
from .sample_data import init_demo

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT.parent / ".env")


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        MODE=os.getenv("BACKEND_MODE", "mock"),
        JWT_SECRET=os.getenv("JWT_SECRET"),
        FRONTEND_ORIGIN=os.getenv("FRONTEND_ORIGIN", "http://127.0.0.1:5173"),
        TRIP_ADMIN_IDS={int(uid) for uid in os.getenv("TRIP_ADMIN_IDS", "").split(",") if uid.strip().isdigit()},
        MAX_CONTENT_LENGTH=32 * 1024,
    )
    app.config.update(config or {})
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    mock = app.config["MODE"] == "mock"
    if not mock and app.config["MODE"] != "mysql":
        raise ValueError("BACKEND_MODE 应为 mock 或 mysql")
    secret = app.config["JWT_SECRET"] or ""
    if len(secret.encode()) < 32 or secret.startswith("change_me"):
        if not mock:
            raise ValueError("请在 .env 设置独立随机 JWT_SECRET，至少 32 字节")
        app.config["JWT_SECRET"] = secrets.token_hex(32)
    if mock:
        folder = ROOT / "instance"
        folder.mkdir(exist_ok=True)
        url = app.config.get("DEMO_URL", f"sqlite:///{(folder / 'demo.db').as_posix()}")
        if not str(url).startswith("sqlite:"):
            raise ValueError("演示仅允许使用 SQLite")
        db = make_engine(url)
        init_demo(db)
    else:
        db = make_engine(mysql_url())
    # 从旧库切换到 v3 时，历史模拟数据的最后一个 id 可作为线上日志边界。
    app.config.setdefault("BEHAVIOR_AFTER_ID", 0 if mock else int(os.getenv("BEHAVIOR_AFTER_ID", "0")))
    app.extensions["db"] = db
    app.config["PUBLIC_DASHBOARD"] = mock or os.getenv("DEMO_MODE", "").lower() == "true"
    CORS(app, resources={r"/api/.*": {"origins": app.config["FRONTEND_ORIGIN"]}})
    app.register_blueprint(api)
    app.register_blueprint(trips)
    app.register_blueprint(studio)
    app.register_blueprint(cross)
    app.register_blueprint(spot_studio)
    app.register_blueprint(dashboard)
    app.extensions["spot_catalog"] = Catalog()
    app.register_blueprint(explore)

    @app.after_request
    def prevent_personal_cache(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # 主站与 MySQL 地图预览共用登录组件。只公开指定的前端文件。
    @app.get("/")
    @app.get("/index.html")
    def frontend():
        return send_from_directory(ROOT.parent / "frontend", "index.html")

    @app.get("/trips")
    def trip_page():
        return send_from_directory(ROOT.parent / "frontend", "trips.html")

    @app.get("/trips/preview")
    def trip_preview():
        return send_from_directory(ROOT.parent / "frontend", "preview.html")

    @app.get("/spot-studio")
    def spot_page():
        return send_from_directory(ROOT.parent / "frontend", "spot-studio.html")

    @app.get("/spot-studio.js")
    @app.get("/spot-studio.css")
    def spot_assets():
        mime = "text/css" if request.path.endswith(".css") else "text/javascript"
        return send_from_directory(ROOT.parent / "frontend", request.path[1:], mimetype=mime)

    @app.get("/studio.js")
    @app.get("/studio.css")
    @app.get("/trips.css")
    @app.get("/trips.js")
    @app.get("/preview.css")
    @app.get("/cross.js")
    @app.get("/preview.js")
    def trip_asset():
        mime = "text/css" if request.path.endswith(".css") else "text/javascript"
        return send_from_directory(ROOT.parent / "frontend", request.path[1:], mimetype=mime)

    def trip_map():
        return send_from_directory(ROOT.parent / "frontend", request.path[1:], mimetype="application/json")

    for slug in ("fujian", *CITY_FILES.values()):
        app.add_url_rule(f"/{slug}.json", view_func=trip_map)

    @app.get("/auth.js")
    def auth_script():
        return send_from_directory(ROOT.parent / "frontend", "auth.js", mimetype="text/javascript")

    @app.get("/d3.min.js")
    def d3():
        return send_from_directory(ROOT.parent / "frontend", "d3.min.js", mimetype="text/javascript")

    @app.get("/landscape.jpg")
    def backdrop():
        return send_from_directory(ROOT.parent / "frontend", "landscape.jpg", mimetype="image/jpeg")

    @app.get("/auth.css")
    def auth_style():
        # 部分 Windows 环境会将 .css 识别为 application/x-css，浏览器会忽略样式。
        return send_from_directory(ROOT.parent / "frontend", "auth.css", mimetype="text/css")

    @app.errorhandler(HTTPException)
    def invalid(exc):
        return jsonify(code=exc.code, msg=exc.description, data=None), exc.code

    @app.errorhandler(SQLAlchemyError)
    def unavailable(exc):
        app.logger.error("数据库异常 %s，请检查连接与表结构", type(exc).__name__)
        return jsonify(code=503, msg="数据库或统计表暂不可用", data=None), 503

    @app.errorhandler(500)
    def failed(exc):
        return jsonify(code=500, msg="服务内部异常", data=None), 500

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--init-db", action="store_true", help="在已创建的 MySQL 库中创建缺失的三张核心表")
    args = parser.parse_args()
    if args.init_db:
        if os.getenv("BACKEND_MODE") != "mysql":
            parser.error("初始化前请先在 .env 指定 BACKEND_MODE=mysql")
        schema.create_all(make_engine(mysql_url()))
        print("已检查用户、景点、行为表。不会导入示例数据或迁移旧表。")
    else:
        app = create_app()
        print("后端模式", app.config["MODE"])
        app.run(host=os.getenv("BACKEND_HOST", "127.0.0.1"), port=int(os.getenv("BACKEND_PORT", "5000")))
