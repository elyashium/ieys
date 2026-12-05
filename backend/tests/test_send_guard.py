import smtplib

import pytest

from app import config, delivery


@pytest.fixture
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("SMTP was contacted")
    monkeypatch.setattr(smtplib, "SMTP", boom)


def test_a_founder_address_raises_before_smtp(monkeypatch, no_network):
    monkeypatch.setattr(config, "TEST_RECIPIENT", "me@example.com")
    monkeypatch.setattr(config, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(config, "SMTP_USER", "me@example.com")
    monkeypatch.setattr(config, "SMTP_PASS", "x")
    msg = delivery.build_message("s", "b", "Founder (Co)")
    msg.replace_header("To", "founder@startup.in")
    with pytest.raises(delivery.SendGuardError):
        delivery.smtp_send(msg)


def test_cc_or_bcc_to_anyone_else_raises(monkeypatch, no_network):
    monkeypatch.setattr(config, "TEST_RECIPIENT", "me@example.com")
    msg = delivery.build_message("s", "b", "Founder (Co)")
    msg["Bcc"] = "founder@startup.in"
    with pytest.raises(delivery.SendGuardError):
        delivery.smtp_send(msg)


def test_test_mode_without_test_recipient_refuses(monkeypatch, no_network):
    monkeypatch.setattr(config, "TEST_RECIPIENT", "")
    with pytest.raises(delivery.SendGuardError):
        delivery.smtp_send(delivery.build_message("s", "b", "x"))


def test_dry_mode_writes_eml_and_sends_nothing(monkeypatch, no_network, tmp_path):
    monkeypatch.setattr(config, "SEND_MODE", "dry")
    monkeypatch.setattr(config, "OUTBOX", tmp_path)
    res = delivery.deliver("subject", "body", "Founder (Co)", "co")
    assert res["kind"] == "previewed"
    eml = (tmp_path / res["eml_path"].split("\\")[-1].split("/")[-1]).read_text()
    assert "X-Draft-For: Founder (Co)" in eml and "founder@" not in eml
