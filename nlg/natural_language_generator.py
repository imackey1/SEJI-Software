import random

from . import dialogue_library as library
from . import dialogue_situations as situations
from . import metadata_interpreter as interpreter


def _class_name(character_class):
    # Accept "Mage" or classes_loot_equipment.FighterClass.MAGE - both mean the same thing.
    return getattr(character_class, "value", character_class)


def generate_dialogue(
    metadata=None,
    situation=None,
    character_class=None,
    skill_key=None,
    actor="Your file",
    target=""
):
    character_class = _class_name(character_class)

    if situation == situations.INTRO:
        return generate_intro(metadata)

    elif situation == situations.ENEMY_INTRO:
        return generate_enemy_dialogue(metadata)

    elif situation == situations.RECRUITMENT_OFFER:
        return generate_recruitment_offer(character_class)

    elif situation == situations.RECRUITMENT_RESPONSE:
        return generate_recruitment_response(metadata, character_class)

    elif situation == situations.RECRUITMENT_REFUSAL:
        return generate_recruitment_refusal(character_class)

    elif situation == situations.ATTACK:
        return _generate_combat_dialogue(
            metadata, situations.ATTACK, character_class
        )

    elif situation == situations.DAMAGE:
        return _generate_combat_dialogue(
            metadata, situations.DAMAGE, character_class
        )

    elif situation == situations.LOW_HEALTH:
        return _generate_combat_dialogue(
            metadata, situations.LOW_HEALTH, character_class
        )

    elif situation == situations.DODGE:
        return _generate_combat_dialogue(
            metadata, situations.DODGE, character_class
        )

    elif situation == situations.SKILL_CALLOUT:
        return generate_skill_callout(skill_key, actor, target)

    elif situation == situations.VICTORY:
        return random.choice(library.VICTORY)

    elif situation == situations.DEFEAT:
        return random.choice(library.DEFEAT)

    # Boss dialogue
    elif situation == situations.BOSS_INTRO:
        return generate_boss_intro()

    elif situation == situations.BOSS_DEFEAT:
        return generate_boss_defeat()

    elif situation == situations.RECYCLE_BIN_INTRO:
        return generate_recycle_bin_intro()

    elif situation == situations.RECYCLE_BIN_TAUNT:
        return generate_recycle_bin_taunt()

    elif situation == situations.RECYCLE_BIN_LOW_HEALTH:
        return generate_recycle_bin_low_health()

    elif situation == situations.RECYCLE_BIN_DEFEAT:
        return generate_recycle_bin_defeat()

    # NPC dialogue
    elif situation == situations.TEACHER_GREETING:
        return generate_teacher_greeting()

    elif situation == situations.SHOPKEEPER_GREETING:
        return generate_shopkeeper_greeting()

    elif situation == situations.FILE_FOR_HIRE_GREETING:
        return generate_file_for_hire_greeting()

    # Team dialogue
    elif situation == situations.TEAMMATE_LEAVING:
        return generate_teammate_leaving()

    elif situation == situations.TEAMMATE_LEARN_SKILL:
        return generate_teammate_learn_skill()

    elif situation == situations.ALLY_KNOCKED_OUT:
        return generate_ally_knocked_out()

    return "Prepare yourself."

def generate_attack_dialogue(character_class = None):
    character_class = _class_name(character_class)
    if character_class in library.CLASS_ATTACKS:
        return random.choice(library.CLASS_ATTACKS[character_class])

    return random.choice(library.ATTACKS)

def generate_damage_dialogue(character_class = None):
    character_class = _class_name(character_class)
    if character_class in library.CLASS_DAMAGE:
        return random.choice(library.CLASS_DAMAGE[character_class])

    return random.choice(library.DAMAGE)

def generate_low_health_dialogue(character_class = None):
    character_class = _class_name(character_class)
    if character_class in library.CLASS_LOW_HEALTH:
        return random.choice(library.CLASS_LOW_HEALTH[character_class])

    return random.choice(library.LOW_HEALTH)

def generate_dodge_dialogue(character_class = None):
    character_class = _class_name(character_class)
    if character_class in library.CLASS_DODGES:
        return random.choice(library.CLASS_DODGES[character_class])

    return random.choice(library.DODGES)

def generate_intro(metadata):
    traits = interpreter.interpret_metadata(metadata)

    greeting = random.choice(library.GREETINGS)
    insult = random.choice(library.INSULTS)

    trait_phrases = []

    for trait in traits:
        if trait in library.TRAIT_PHRASES:
            trait_phrases.append(
                random.choice(library.TRAIT_PHRASES[trait])
            )

    if trait_phrases:
        trait_phrase = random.choice(trait_phrases)
    else:
        trait_phrase = "I'm full of surprises."

    return f"{greeting} {trait_phrase} You're a {insult}"

def generate_enemy_dialogue(metadata):
    traits = interpreter.interpret_metadata(metadata)

    dialogue_options = []

    for trait in traits:
        if trait in library.ENEMY_PHRASES:
            dialogue_options.extend(library.ENEMY_PHRASES[trait])

    if dialogue_options:
        phrase = random.choice(dialogue_options)
    else:
        phrase = "Prepare yourself."

    ending = random.choice(library.ENEMY_ENDINGS)

    return f"{phrase} {ending}" 

def _generate_combat_dialogue(metadata, situation, character_class=None):
    character_class = _class_name(character_class)
    traits = interpreter.interpret_metadata(metadata)

    # First priority: class + metadata trait combination.
    class_dialogue = library.CLASS_TRAIT_COMBAT_DIALOGUE.get(
        character_class, {}
    ).get(situation, {})

    for trait in traits:
        if trait in class_dialogue:
            return random.choice(class_dialogue[trait])

    # Second priority: metadata trait dialogue.
    trait_dialogue = library.TRAIT_COMBAT_DIALOGUE.get(situation, {})

    for trait in traits:
        if trait in trait_dialogue:
            return random.choice(trait_dialogue[trait])

    # Third priority: existing class-specific dialogue.
    class_dialogue_fallbacks = {
        situations.ATTACK: library.CLASS_ATTACKS,
        situations.DAMAGE: library.CLASS_DAMAGE,
        situations.LOW_HEALTH: library.CLASS_LOW_HEALTH,
        situations.DODGE: library.CLASS_DODGES,
    }

    generic_fallbacks = {
        situations.ATTACK: library.ATTACKS,
        situations.DAMAGE: library.DAMAGE,
        situations.LOW_HEALTH: library.LOW_HEALTH,
        situations.DODGE: library.DODGES,
    }

    class_lines = class_dialogue_fallbacks[situation]

    if character_class in class_lines:
        return random.choice(class_lines[character_class])

    # Final priority: existing generic dialogue.
    return random.choice(generic_fallbacks[situation])

def generate_recruitment_offer(character_class=None):
    character_class = _class_name(character_class)

    if character_class in library.CLASS_RECRUITMENT_OFFERS:
        return random.choice(
            library.CLASS_RECRUITMENT_OFFERS[character_class]
        )

    return random.choice(library.RECRUITMENT_OFFERS)


def generate_recruitment_response(metadata, character_class=None):
    character_class = _class_name(character_class)
    traits = interpreter.interpret_metadata(metadata)

    # First priority: specific metadata traits.
    trait_priority = [
        "hidden",
        "backup",
        "script",
        "executable",
        "large",
        "small",
    ]

    for trait in trait_priority:
        if trait in traits and trait in library.TRAIT_RECRUITMENT_RESPONSES:
            return random.choice(
                library.TRAIT_RECRUITMENT_RESPONSES[trait]
            )

    # Second priority: class-specific recruitment response.
    if character_class in library.CLASS_RECRUITMENT_RESPONSES:
        return random.choice(
            library.CLASS_RECRUITMENT_RESPONSES[character_class]
        )

    # Final priority: generic response.
    return random.choice(library.RECRUITMENT_RESPONSES)


def generate_recruitment_refusal(character_class=None):
    character_class = _class_name(character_class)

    if character_class in library.CLASS_RECRUITMENT_REFUSALS:
        return random.choice(library.CLASS_RECRUITMENT_REFUSALS[character_class])

    return random.choice(library.RECRUITMENT_REFUSALS)

# Skill dialogue

def generate_skill_callout(skill_key, actor, target=""):
    lines = library.SKILL_CALLOUTS.get(skill_key)

    if not lines:
        return f"{actor} used {skill_key}!"

    return random.choice(lines).format(
        actor=actor,
        target=target
    )


# Boss dialogue

def generate_boss_intro():
    return random.choice(library.BOSS_INTRO)


def generate_boss_defeat():
    return random.choice(library.BOSS_DEFEAT)


def generate_recycle_bin_intro():
    return random.choice(library.RECYCLE_BIN_INTRO)


def generate_recycle_bin_taunt():
    return random.choice(library.RECYCLE_BIN_TAUNTS)


def generate_recycle_bin_low_health():
    return random.choice(library.RECYCLE_BIN_LOW_HEALTH)


def generate_recycle_bin_defeat():
    return random.choice(library.RECYCLE_BIN_DEFEAT)


# NPC dialogue

def generate_teacher_greeting():
    return random.choice(library.TEACHER_GREETINGS)


def generate_shopkeeper_greeting():
    return random.choice(library.SHOPKEEPER_GREETINGS)


def generate_file_for_hire_greeting():
    return random.choice(library.FILE_FOR_HIRE_GREETINGS)


# Team dialogue

def generate_teammate_leaving():
    return random.choice(library.TEAMMATE_LEAVING)


def generate_teammate_learn_skill():
    return random.choice(library.TEAMMATE_LEARN_SKILL)


def generate_ally_knocked_out():
    return random.choice(library.ALLY_KNOCKED_OUT)