"""Optional local test application; production runs core.app.main directly."""
import os
from pathlib import Path

from core.app.config import ServiceSettings
from core.app.main import create_app as create_core_app
from .demo_engine import DemoEngine
from .web_routes import install_test_ui
from .selectable_engine import SelectableInterviewEngine

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# 功能：在正式服务外部装配演示引擎和测试网页，确保核心工程不依赖测试代码。
def create_app(store=None, backend=None, engine=None, token=None, background=True, testing_ui=None):
    config = ServiceSettings()
    if engine is None and config.demo_mode:
        engine = DemoEngine()
    if engine is None and not config.demo_mode:
        profile_root = PROJECT_ROOT / 'model_profiles'
        profiles = {
            name: profile_root / (name + '.env')
            for name in ('glm-flashx', 'qwen-flash')
            if (profile_root / (name + '.env')).is_file()
        }
        if profiles:
            default_profile = os.getenv('INTERVIEW_PROFILE', 'glm-flashx')
            engine = SelectableInterviewEngine(profiles, default_profile)
    app = create_core_app(store=store, backend=backend, engine=engine, token=token, background=background)
    if testing_ui is None:
        testing_ui = config.enable_test_ui
    if testing_ui:
        install_test_ui(app, app.state.service.backend, app.state.requires_authentication)
    return app
