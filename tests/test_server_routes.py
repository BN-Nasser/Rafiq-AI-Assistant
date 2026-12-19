"""Guard: the server.py split must preserve every registered route.

Frozen from the app before config/server.py was split into config/routes/.
If a route is intentionally added or removed, update EXPECTED in the same commit.
"""
from config.server import app

EXPECTED = [('POST', '/api/chat'), ('POST', '/api/chat/whatsapp'), ('GET', '/api/config'), ('GET', '/api/config/channels'), ('POST', '/api/config/channels'), ('POST', '/api/config/env'), ('GET', '/api/download/{job_id}/{format}'), ('GET', '/api/email/drafts/pending'), ('GET', '/api/email/messages'), ('GET', '/api/email/messages/{message_id}'), ('POST', '/api/email/drafts/{draft_id}/send'), ('GET', '/api/email/today'), ('POST', '/api/execution/code/execute'), ('GET', '/api/execution/code/sandbox/status'), ('GET', '/api/execution/computer-use/screenshot'), ('POST', '/api/file/analyze'), ('POST', '/api/file/eda/run'), ('GET', '/api/file/eda/status/{task_id}'), ('POST', '/api/gateway/approve'), ('GET', '/api/gateway/sessions'), ('GET', '/api/gateway/status'), ('GET', '/api/gmail/auth'), ('GET', '/api/gmail/status'), ('GET', '/api/health'), ('GET', '/api/integrations/calendar/events'), ('GET', '/api/integrations/google/login'), ('POST', '/api/integrations/save-config'), ('POST', '/api/integrations/setup'), ('GET', '/api/integrations/status'), ('GET', '/api/integrations/whatsapp/qr'), ('POST', '/api/integrations/whatsapp/reset'), ('GET', '/api/interests'), ('POST', '/api/interests'), ('POST', '/api/meeting/jitsi/join'), ('POST', '/api/meeting/jitsi/leave'), ('GET', '/api/meeting/jitsi/status'), ('POST', '/api/meeting/upload'), ('POST', '/api/memory/compact'), ('DELETE', '/api/memory/documents/{doc_id}'), ('GET', '/api/memory/graph'), ('POST', '/api/memory/index'), ('POST', '/api/memory/maintenance/preview'), ('POST', '/api/memory/maintenance/run'), ('GET', '/api/memory/stats'), ('GET', '/api/models'), ('GET', '/api/models/active'), ('POST', '/api/models/load'), ('POST', '/api/onboarding/complete'), ('POST', '/api/onboarding/reset'), ('GET', '/api/onboarding/status'), ('GET', '/api/personalities'), ('GET', '/api/presentation/download/{filename}'), ('POST', '/api/presentation/preview'), ('POST', '/api/presentation/render'), ('POST', '/api/profile/update'), ('GET', '/api/status/{job_id}'), ('POST', '/api/system/companion/toggle'), ('POST', '/api/system/companion/toggle-autostart'), ('GET', '/api/system/models/providers'), ('GET', '/api/system/models/status'), ('POST', '/api/tasks/approve'), ('POST', '/api/tasks/commit'), ('POST', '/api/tasks/generate'), ('GET', '/api/tasks/list'), ('POST', '/api/tasks/preview'), ('POST', '/api/tasks/update'), ('POST', '/api/tasks/upload'), ('POST', '/api/tts'), ('GET', '/api/whatsapp/check-number/{phone}'), ('GET', '/api/whatsapp/contacts'), ('GET', '/api/whatsapp/contacts-cache'), ('GET', '/api/whatsapp/directory'), ('POST', '/api/whatsapp/directory/sync-apply'), ('POST', '/api/whatsapp/directory/sync-preview'), ('GET', '/api/whatsapp/groups/resolve'), ('POST', '/api/whatsapp/groups/send'), ('GET', '/api/whatsapp/groups/send-status/{batch_id}'), ('POST', '/api/whatsapp/groups/send-preview'), ('GET', '/api/whatsapp/message-status/{message_id}'), ('GET', '/api/whatsapp/profile-picture/{contact_id:path}'), ('POST', '/api/whatsapp/send-contact'), ('POST', '/api/whatsapp/send-location'), ('POST', '/api/whatsapp/send-sticker'), ('POST', '/api/whatsapp/send-voice'), ('GET', '/api/whatsapp/settings'), ('PUT', '/api/whatsapp/settings'), ('GET', '/api/whatsapp/summary'), ('POST', '/api/whatsapp/sync-contacts'), ('GET', '/api/whatsapp/wa-groups'), ('GET', '/api/whatsapp/whitelist'), ('POST', '/api/whatsapp/whitelist'), ('DELETE', '/api/whatsapp/whitelist/{group_id}'), ('PUT', '/api/whatsapp/whitelist/{group_id}'), ('POST', '/api/whatsapp/whitelist/{group_id}/send'), ('GET', '/docs'), ('GET', '/docs/oauth2-redirect'), ('GET', '/openapi.json'), ('GET', '/redoc'), ('POST', '/webhook/telegram'), ('POST', '/webhook/whatsapp')]


def _expand(rs):
    out = []
    for r in rs:
        if type(r).__name__ == "_IncludedRouter":
            out += _expand(r.original_router.routes)
        else:
            out.append(r)
    return out


def test_all_routes_preserved():
    routes = set()
    for r in _expand(app.routes):
        methods = getattr(r, "methods", None)
        path = getattr(r, "path", None)
        if methods and path:
            for m in sorted(methods - {"HEAD", "OPTIONS"}):
                routes.add((m, path))
    assert routes == set(EXPECTED)
