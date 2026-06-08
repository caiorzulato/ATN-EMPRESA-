import re


def validar_email(email):
    return bool(email and re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email))


def senha_forte(senha):
    return bool(senha and len(senha) >= 8)


def test_email_valido():
    assert validar_email("admin@atn.com")


def test_email_invalido():
    assert not validar_email("admin-atn")


def test_senha_minima():
    assert senha_forte("12345678")
    assert not senha_forte("123")
