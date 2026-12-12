"""Operating permissions and route names for the service."""
from domain import clinic_classes, trial_channels, learner_impressions, trial_attendance, channel_predictors, class_placement

ALL = ('admin', 'operator', 'viewer')
TEAM = ('admin', 'operator')
ADMIN = ('admin',)

OPERATIONS = {
    'register-clinic-class': (clinic_classes.register, TEAM),
    'revise-clinic-class': (clinic_classes.revise, TEAM),
    'withdraw-clinic-class': (clinic_classes.withdraw, ADMIN),
    'browse-clinic-class': (clinic_classes.browse, ALL),
    'revisions-clinic-class': (clinic_classes.revisions, TEAM),
    'get-clinic-class': (clinic_classes.current, ALL),
    'class-admission-window': (clinic_classes.evaluate, ALL),
    'register-trial-channel': (trial_channels.register, TEAM),
    'revise-trial-channel': (trial_channels.revise, TEAM),
    'withdraw-trial-channel': (trial_channels.withdraw, ADMIN),
    'browse-trial-channel': (trial_channels.browse, ALL),
    'revisions-trial-channel': (trial_channels.revisions, TEAM),
    'get-trial-channel': (trial_channels.current, ALL),
    'trial-channel-status': (trial_channels.evaluate, ALL),
    'register-lesson-impression': (learner_impressions.register, TEAM),
    'revise-lesson-impression': (learner_impressions.revise, TEAM),
    'withdraw-lesson-impression': (learner_impressions.withdraw, ADMIN),
    'browse-lesson-impression': (learner_impressions.browse, ALL),
    'revisions-lesson-impression': (learner_impressions.revisions, TEAM),
    'get-lesson-impression': (learner_impressions.current, ALL),
    'mature-learning-impressions': (learner_impressions.evaluate, ALL),
    'register-attendance-record': (trial_attendance.register, TEAM),
    'revise-attendance-record': (trial_attendance.revise, TEAM),
    'withdraw-attendance-record': (trial_attendance.withdraw, ADMIN),
    'browse-attendance-record': (trial_attendance.browse, ALL),
    'revisions-attendance-record': (trial_attendance.revisions, TEAM),
    'get-attendance-record': (trial_attendance.current, ALL),
    'attribute-trial-enrollment': (trial_attendance.evaluate, ALL),
    'register-channel-policy': (channel_predictors.register, TEAM),
    'revise-channel-policy': (channel_predictors.revise, TEAM),
    'withdraw-channel-policy': (channel_predictors.withdraw, ADMIN),
    'browse-channel-policy': (channel_predictors.browse, ALL),
    'revisions-channel-policy': (channel_predictors.revisions, TEAM),
    'get-channel-policy': (channel_predictors.current, ALL),
    'recommend-class-trial-channel': (channel_predictors.evaluate, ALL),
    'register-placement-fallback': (class_placement.register_fallback, TEAM),
    'get-placement-fallback': (class_placement.fallback_status, ALL),
    'tentative-class-placement': (class_placement.tentative, TEAM),
    'get-class-placement': (class_placement.current, ALL),
    'finalize-class-placement': (class_placement.finalize, TEAM),
    'revisions-class-placement': (class_placement.revisions, TEAM),
}

# Mutable evidence, revocations and revisions must be checked on every request.
NO_REPLAY = frozenset(OPERATIONS)

# High-frequency placement queries run in a read transaction and write no audit event.
READONLY = frozenset({'get-class-placement', 'get-placement-fallback'})
