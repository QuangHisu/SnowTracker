import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings

@pytest.fixture
def client():
    with TestClient(create_app(Settings(app_mode='demo',api_token=''))) as c:
        yield c

@pytest.fixture
def trip():
    return {'origin':{'latitude':45.4906,'longitude':-73.5814},'destination':{'latitude':45.5048,'longitude':-73.6138},'destination_name':'Université de Montréal'}
