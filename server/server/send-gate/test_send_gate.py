"""python3 -m pytest test_send_gate.py"""
import send_gate as g

OK = {"you@example.com"}


def p(service, name, **args):
    return g.problem(service, name, args, OK)


def test_mail_to_self_passes():
    assert p("Gmail", "send_message", to=["you@example.com"]) is None
    assert p("Gmail", "reply", to=["Alejo <you@example.com>"], messageId="x") is None


def test_mail_to_others_is_refused():
    assert p("Gmail", "send_message", to=["a@b.co"])
    assert p("Gmail", "send_message", to=["you@example.com"], cc=["a@b.co"])
    assert p("Gmail", "send_message", to="you@example.com, a@b.co")
    assert p("Gmail", "reply", messageId="x", body="hi")  # no `to`: the thread's sender
    assert p("Gmail", "reply", to=["you@example.com"], replyAll=True)
    assert p("Gmail", "forward", messageId="x", to=["a@b.co"])
    assert p("Gmail", "forward", messageId="x")
    assert p("Gmail", "send_message", draftId="d", to=["you@example.com"])


def test_drafts_and_reads_pass():
    assert p("Gmail", "create_draft", to=["a@b.co"]) is None
    assert p("Slack", "slack_send_message_draft", channel_id="C1") is None
    assert p("Google_Drive", "create_file") is None


def test_slack_calendar_drive():
    assert p("Slack", "slack_send_message", channel_id="C1")
    assert p("Slack", "slack_schedule_message", channel_id="C1")
    assert p("Google_Calendar", "respond_to_event", eventId="e")
    assert p("Google_Calendar", "create_event", summary="x") is None
    assert p("Google_Calendar", "create_event", attendees=[{"email": "a@b.co"}])
    assert p("Google_Calendar", "create_event", attendees=[{"email": "you@example.com"}]) is None
    assert p("Google_Calendar", "update_event", eventId="e", addedAttendeeEmails=["a@b.co"])
    assert p("Google_Drive", "share_file", fileId="f")
