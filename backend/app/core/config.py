"""配置。从环境变量和 backend/.env 读取，缺省值保证零配置也能跑。"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "奶油研究所 API"
    version: str = "0.1.0"
    debug: bool = True

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_timeout: int = 30

    # 管理员口令。留空表示关闭换图入口，上传接口一律拒绝，
    # 这样默认配置下这个功能是关着的，不会因为忘记配而裸奔。
    admin_token: str = ""
    # 单张图上限，单位 MB。手机直出照片常见 3 到 6 MB，压完只剩几十 KB
    upload_max_mb: int = 6
    # 压缩时长边最多多少像素。菜单卡最大也就三百多像素宽，一千足够清晰
    upload_max_side: int = 1000


settings = Settings()
