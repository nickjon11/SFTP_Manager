"""Startup decisions for the active OS account, independent of the Qt UI."""
from .version import APP_VERSION

WELCOME = 'onboarding/show_welcome'
DECISION = 'onboarding/wizard_action'
COMPLETED = 'onboarding/completed'


def needs_setup(settings):
    if not settings.value(COMPLETED, False, type=bool):
        return True
    if settings.value(DECISION, '') in ('finished', 'skipped'):
        return False
    # Before 1.0.5.1, any pre-existing key could cause a spurious completion.
    # The old wizard wrote a profile on Finish, but not on auto-completion.
    return not settings.contains('onboarding/profile')


def show_welcome(settings):
    return settings.value(WELCOME, True, type=bool)


def finish_setup(settings, skipped):
    settings.setValue(DECISION, 'skipped' if skipped else 'finished')
    settings.setValue(COMPLETED, True)
    settings.sync()


def adopt_settings(settings):
    # All releases share the same QSettings location. Only write new metadata
    # and missing defaults. Never deserialize/rewrite server records here.
    if not settings.contains(WELCOME):
        settings.setValue(WELCOME, True)
    if settings.value('startup/settings_version', '') != APP_VERSION:
        settings.setValue('startup/settings_version', APP_VERSION)
    settings.sync()
