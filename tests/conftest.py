import pytest

from .helpers import MemoryAnki


@pytest.fixture
def client():
    return MemoryAnki()
