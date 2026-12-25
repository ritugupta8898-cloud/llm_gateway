import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from backend import auth
def test_valid_api_key(monkeypatch):
 
    monkeypatch.setattr(auth, "KEY", "test")

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="test"
    )

    
    result = auth.require_api_key(credentials)
    assert result == True

def test_valid_api_key_Wrong(monkeypatch):
 
    monkeypatch.setattr(auth, "KEY", "test-secret")

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="Wrong"
    )

    with pytest.raises(HTTPException) as err:
            result = auth.require_api_key(credentials)
            assert result == True
    assert err.value.status_code == 401 

def test_valid_api_key_None(monkeypatch):
 
    monkeypatch.setattr(auth, "KEY", "test-secret")

    with pytest.raises(HTTPException) as err:
            result = auth.require_api_key(None)
            assert result == True
    assert err.value.status_code == 401     

def test_valid_api_key_Any_String(monkeypatch):
 
    monkeypatch.setattr(auth, "KEY", None)

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="any_string"
    )

    with pytest.raises(HTTPException) as err:
            result = auth.require_api_key(credentials)
            assert result == True
    assert err.value.status_code == 401     