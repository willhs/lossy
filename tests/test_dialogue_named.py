"""Stage 3's dialogue rule: who the subtitles are allowed to add to the roster."""

from encode import _add_dialogue_named


def _credit(display_name):
    return {"display_name": display_name, "actor": "", "name_key": display_name.lower().replace(" ", "_")}


def _shots(*lines):
    """One shot per line, each 2 s long, with the line as its subtitle."""
    return [{"index": i, "start_s": 2.0 * i, "end_s": 2.0 * i + 2, "dialogue": [{"text": line}]}
            for i, line in enumerate(lines)]


def _added(display_name, prompts, dialog=None):
    """{name: shots} of the entries the rule adds to an empty roster."""
    roster = []
    _add_dialogue_named(roster, [_credit(display_name)], prompts, *([dialog] if dialog else []))
    return {c["name"]: c["shots"] for c in roster}


def test_someone_only_talked_about_is_not_added():
    prompts = _shots("It's a pity Bilbo didn't kill him.", "It is pity that stayed Bilbo's hand.",
                     "The pity of Bilbo may rule the fate of many.", "Bilbo was meant to find the ring.")
    assert _added("Bilbo", prompts) == {}


def test_a_common_noun_credit_is_not_added_by_its_ordinary_use():
    prompts = _shots("Aren't you a little short for a stormtrooper?", "Every Stormtrooper has one.")
    assert _added("Stormtrooper", prompts) == {}


def test_a_lowercase_word_of_address_is_not_the_credit():
    prompts = _shots("Hey, man.", "Thanks, man.")
    assert _added("Man", prompts) == {}


def test_speaking_to_someone_adds_them_with_every_shot_that_names_them():
    prompts = _shots("- Uncle Owen. - Yeah?", "Uncle Owen, what about that one?", "Tell Uncle Owen I left.")
    assert _added("Uncle Owen", prompts) == {"uncle_owen": [0, 1, 2]}


def test_a_radio_call_and_a_reply_add_the_call_sign():
    prompts = _shots("How many guns do you think, Gold Five?", "Gold Five to Red Leader, lost Tiree.")
    assert _added("Gold Five", prompts) == {"gold_five": [0, 1]}


def test_someone_introducing_themselves_is_added():
    prompts = _shots("I'm the Dude, man.", "and that's the Dude,")
    assert _added("The Dude", prompts) == {"the_dude": [0, 1]}


def test_a_speaker_label_adds_the_speaker():
    prompts = _shots("HAGRID: Over here!", "HAGRID: This way.")
    assert _added("Hagrid", prompts) == {"hagrid": [0, 1]}


def test_top_level_dialog_is_read_when_no_shot_carries_its_own():
    prompts = [{"index": i, "start_s": 2.0 * i, "end_s": 2.0 * i + 2, "dialogue": None} for i in range(3)]
    dialog = [{"start_s": 0.5, "end_s": 1.5, "text": "Cheryl, come here."},
              {"start_s": 4.5, "end_s": 5.5, "text": "What is it, Cheryl?"}]
    assert _added("Cheryl", prompts, dialog) == {"cheryl": [0, 2]}
