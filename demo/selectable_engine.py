"""Test-only routing across configured interview-model profiles."""
from pathlib import Path

from core.app.concurrency import ModelGate
from core.app.config import ServiceSettings
from core.app.interview_engine import InterviewEngine
from core.interview.config import load_settings_from_env


class SelectableInterviewEngine:
    """Bind one interview engine to each local test consultation."""

    # 功能：预加载允许在测试页面选择的问诊模型，并共享总体并发限制。
    def __init__(self, profiles: dict[str, Path], default_profile: str):
        if default_profile not in profiles:
            raise ValueError('The default interview profile is not available.')
        service = ServiceSettings()
        gate = ModelGate(limit=service.max_concurrent_model_calls,
                         queue_timeout=service.model_queue_timeout_seconds)
        self.engines = {}
        self.profile_models = {}
        for name, path in profiles.items():
            settings = load_settings_from_env(path)
            self.engines[name] = InterviewEngine(settings=settings, model_gate=gate)
            self.profile_models[name] = settings.llm_model
        self.default_profile = default_profile
        self.consultation_profiles = {}

    # 功能：列出网页可选的问诊模型，不返回 URL、密钥或供应商凭据。
    def available_profiles(self):
        return [
            {'id': name, 'model': self.profile_models[name], 'default': name == self.default_profile}
            for name in self.engines
        ]

    # 功能：在问诊开始前固定模型；同一问诊不能在中途改用另一个模型。
    def select_profile(self, consultation_id, profile):
        if profile not in self.engines:
            raise ValueError('The selected interview profile is unavailable.')
        existing = self.consultation_profiles.get(consultation_id)
        if existing is not None and existing != profile:
            raise ValueError('The consultation is already bound to a different interview profile.')
        self.consultation_profiles[consultation_id] = profile

    def _profile_for_context(self, context):
        consultation_id = context.get('todays_visit', {}).get('consultation_id')
        return self.consultation_profiles.get(consultation_id, self.default_profile)

    def _engine_for_state(self, state):
        profile = state.get('interview_profile') or self.consultation_profiles.get(state['consultation_id'], self.default_profile)
        if profile not in self.engines:
            raise ValueError('The saved interview profile is unavailable.')
        state['interview_profile'] = profile
        return self.engines[profile]

    def resolve_internal_engine(self, state):
        """Research jobs use the same persisted model binding as this consultation."""
        return self._engine_for_state(state)

    # 功能：把完整问诊生命周期交给会话已绑定的同一个模型引擎。
    def first_question(self, context):
        return self.engines[self._profile_for_context(context)].first_question(context)

    def on_message(self, state, message):
        return self._engine_for_state(state).on_message(state, message)

    def on_measurements(self, state, submission):
        return self._engine_for_state(state).on_measurements(state, submission)

    # 功能：在对应会话模型下检查后台初始化测量，保持与正式HTTP启动流程一致。
    def on_context_measurements(self, state, submission):
        return self._engine_for_state(state).on_context_measurements(state, submission)

    # These hooks are also capability checks in ConsultationService. Omitting
    # them silently bypasses pre-intake review for the web/profile entry point.
    def on_pre_intake_message(self, state, message):
        return self._engine_for_state(state).on_pre_intake_message(state, message)

    def continue_from_pre_intake(self, state):
        return self._engine_for_state(state).continue_from_pre_intake(state)

    def screen_text(self, state, session):
        return self._engine_for_state(state).screen_text(state, session)

    def on_summary_confirmed(self, state):
        return self._engine_for_state(state).on_summary_confirmed(state)

    def summary(self, state):
        return self._engine_for_state(state).summary(state)

    def internal_differential(self, state):
        return self._engine_for_state(state).internal_differential(state)

    def interpret_summary_reply(self, state, text):
        return self._engine_for_state(state).interpret_summary_reply(state, text)
