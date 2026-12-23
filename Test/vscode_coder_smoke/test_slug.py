import pytest
from slug import slugify

def test_slugify():
    assert slugify('Hello World') == 'hello-world'
    assert slugify('  A  b!! ') == 'a-b'
    assert slugify('') == ''
