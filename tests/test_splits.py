import json
import os

SPLITS = os.path.join(os.path.dirname(__file__), "..", "ml", "splits.json")


def test_no_actor_is_in_two_splits():
    with open(SPLITS) as f:
        splits = json.load(f)["actors"]
    assert set(splits) == {"train", "validation", "test"}
    everyone = [actor for actors in splits.values() for actor in actors]
    assert len(everyone) == len(set(everyone)) == 91
