from core.approvals import DEFAULT_POLICY, ApprovalPolicy, Decision, Risk, classify


def test_read_and_write_allowed():
    policy = ApprovalPolicy()
    assert policy.decide("search emails") is Decision.ALLOW
    assert policy.decide("create draft note") is Decision.ALLOW


def test_external_and_destructive_ask_by_default():
    policy = ApprovalPolicy()
    assert policy.decide("send email") is Decision.ASK
    assert policy.decide("delete file") is Decision.ASK


def test_standing_grant_allows_external_not_deletion():
    # Mohamed's rule: always-allow except deletions.
    assert DEFAULT_POLICY.decide("publish image") is Decision.ALLOW
    assert DEFAULT_POLICY.decide("delete token") is Decision.ASK
    assert DEFAULT_POLICY.decide("امسح الملف") is Decision.ASK


def test_declared_risk_cannot_be_lowered_by_name():
    assert classify("delete everything", declared=Risk.READ) is Risk.DESTRUCTIVE
    assert classify("read status", declared=Risk.EXTERNAL) is Risk.EXTERNAL
