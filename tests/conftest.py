import pytest
@pytest.fixture(autouse=True, scope="session")
def mock_bluetooth_adapters(): yield
