"""Checks on the download script. They use a stand-in for the internet, so no network is needed."""
import hashlib

import pytest

import get_data

ROW = {"filename": "drive.mat", "storage_link": "https://example.org/drive", "sha256_published_by_mendeley":
       hashlib.sha256(b"real data").hexdigest()}


@pytest.fixture
def internet(tmp_path, monkeypatch):
    """Answers each download with the next item: an error to raise, or the bytes to save."""
    answers = []

    def download(link, path):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        path.write_bytes(answer)
    monkeypatch.setattr(get_data, "DATA", tmp_path)
    monkeypatch.setattr(get_data.urllib.request, "urlretrieve", download)
    monkeypatch.setattr(get_data.time, "sleep", lambda seconds: None)
    return answers


def test_one_dropped_connection_does_not_stop_the_download(internet):
    # In a clean install, one reset out of 208 downloads used to end the script with an error.
    internet += [ConnectionResetError("reset"), b"half a fi", b"real data"]
    assert get_data.get_one(ROW)
    assert get_data.get_one(ROW) and not internet  # a good file is kept, and not downloaded again


def test_a_file_that_never_arrives_or_is_wrong_is_reported_as_bad(internet):
    internet += [ConnectionResetError("reset")] * 3
    assert not get_data.get_one(ROW)
    internet += [b"wrong"] * 3
    assert not get_data.get_one(ROW)
