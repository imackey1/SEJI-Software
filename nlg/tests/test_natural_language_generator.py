# Run from the project root:
#     python -m unittest discover -v

import time
import unittest
from types import SimpleNamespace

from nlg import dialogue_library as library
from nlg import dialogue_situations as situations
from nlg import metadata_interpreter as interpreter
from nlg import natural_language_generator as nlg


class TestMetadataInterpreter(unittest.TestCase):

    def test_dictionary_metadata(self):
        metadata = {
            "file_type": ".exe",
            "file_size": 150_000_000,
            "created": "2020-01-01",
            "modified": "2026-01-01",
        }

        traits = interpreter.interpret_metadata(metadata)

        self.assertIn("large", traits)
        self.assertIn("application", traits)
        self.assertIn("old", traits)

    def test_file_record_metadata(self):
        metadata = SimpleNamespace(
            name="Hidden_Backup.txt",
            extension=".txt",
            size_bytes=500_000,
            is_hidden=True,
            is_system=False,
            word_count=2500,
        )

        traits = interpreter.interpret_metadata(metadata)

        expected_traits = {
            "small",
            "document",
            "text_heavy",
            "hidden",
            "backup",
        }

        self.assertTrue(expected_traits.issubset(set(traits)))

    def test_system_file_trait(self):
        metadata = SimpleNamespace(
            name="system.exe",
            extension=".exe",
            size_bytes=500_000,
            is_hidden=False,
            is_system=True,
            word_count=0,
        )

        traits = interpreter.interpret_metadata(metadata)

        self.assertIn("system", traits)
        self.assertIn("executable", traits)


class TestDialogueGeneration(unittest.TestCase):

    def test_intro_generates_text(self):
        metadata = SimpleNamespace(
            name="enemy.txt",
            extension=".txt",
            size_bytes=500_000,
            is_hidden=False,
            is_system=False,
            word_count=1500,
        )

        dialogue = nlg.generate_dialogue(
            metadata,
            situations.INTRO,
        )

        self.assertIsInstance(dialogue, str)
        self.assertTrue(dialogue.strip())

    def test_enemy_dialogue_generates_text(self):
        metadata = SimpleNamespace(
            name="enemy.exe",
            extension=".exe",
            size_bytes=500_000,
            is_hidden=False,
            is_system=False,
            word_count=0,
        )

        dialogue = nlg.generate_enemy_dialogue(metadata)

        self.assertIsInstance(dialogue, str)
        self.assertTrue(dialogue.strip())

    def test_combat_situations_generate_text(self):
        combat_situations = [
            situations.ATTACK,
            situations.DAMAGE,
            situations.LOW_HEALTH,
            situations.DODGE,
            situations.VICTORY,
            situations.DEFEAT,
        ]

        for situation in combat_situations:
            with self.subTest(situation=situation):
                dialogue = nlg.generate_dialogue(
                    {},
                    situation,
                    character_class="Mage",
                )

                self.assertIsInstance(dialogue, str)
                self.assertTrue(dialogue.strip())
 
class TestMetadataEdgeCases(unittest.TestCase):

    def test_missing_metadata(self):
        self.assertEqual(interpreter.interpret_metadata(None), [])

    def test_empty_dictionary(self):
        traits = interpreter.interpret_metadata({})
        self.assertIn("small", traits)

    def test_unknown_extension(self):
        metadata = {
            "name": "mystery.xyz",
            "extension": ".xyz",
            "size_bytes": 500,
        }

        traits = interpreter.interpret_metadata(metadata)

        self.assertIn("small", traits)
        self.assertNotIn("document", traits)
        self.assertNotIn("application", traits)

    def test_invalid_size_and_word_count(self):
        metadata = {
            "name": "test.txt",
            "extension": ".txt",
            "size_bytes": "invalid",
            "word_count": None,
        }

        traits = interpreter.interpret_metadata(metadata)

        self.assertIn("small", traits)
        self.assertIn("document", traits)
        self.assertNotIn("text_heavy", traits)

    def test_invalid_dates_are_ignored(self):
        metadata = {
            "name": "test.txt",
            "extension": ".txt",
            "size_bytes": 500,
            "created": "not-a-date",
            "modified": "invalid",
        }

        traits = interpreter.interpret_metadata(metadata)

        self.assertNotIn("new", traits)
        self.assertNotIn("old", traits)
        self.assertNotIn("recently_modified", traits)
        self.assertNotIn("stale", traits)



class TestWorksWithScannerAndClassifier(unittest.TestCase):
    """The shapes the rest of the project actually hands to the NLG."""

    def test_scanner_timestamps_produce_age_traits(self):
        # scanner.DesktopItem gives created/modified as seconds since 1970
        now = time.time()
        metadata = SimpleNamespace(
            name="Chrome",
            filename="Chrome_backup.lnk",
            extension=".lnk",
            size_bytes=2_000,
            is_hidden=False,
            is_system=False,
            word_count=0,
            created=now - 3 * 365 * 24 * 3600,
            modified=now - 2 * 24 * 3600,
        )

        traits = interpreter.interpret_metadata(metadata)

        self.assertIn("old", traits)
        self.assertIn("recently_modified", traits)
        self.assertIn("backup", traits)  # read from the real filename, not the display name

    def test_fighter_class_enum_gets_class_specific_lines(self):
        class FakeFighterClass:  # stands in for classes_loot_equipment.FighterClass.MAGE
            value = "Mage"

        for _ in range(20):
            line = nlg.generate_dialogue({}, situations.ATTACK, character_class=FakeFighterClass())
            self.assertIn(line, library.CLASS_ATTACKS["Mage"])

    def test_class_and_metadata_combat_dialogue(self):
        metadata = {
            "name": "spell.py",
            "extension": ".py",
            "size_bytes": 5_000,
        }

        dialogue = nlg.generate_dialogue(
            metadata,
            situations.ATTACK,
            character_class="Mage",
        )

        self.assertIn(
            dialogue,
            library.CLASS_TRAIT_COMBAT_DIALOGUE["Mage"]["attack"]["script"]
        )

    def test_metadata_combat_dialogue_without_class_match(self):
        metadata = {
            "name": "large_file.bin",
            "extension": ".bin",
            "size_bytes": 150_000_000,
        }

        dialogue = nlg.generate_dialogue(
            metadata,
            situations.ATTACK,
            character_class="Unknown",
        )

        self.assertIn(
            dialogue,
            library.TRAIT_COMBAT_DIALOGUE["attack"]["large"]
        )

    def test_existing_class_dialogue_is_fallback(self):
        dialogue = nlg.generate_dialogue(
            {},
            situations.ATTACK,
            character_class="Mage",
        )

        self.assertIn(dialogue, library.CLASS_ATTACKS["Mage"])

    
    def test_class_trait_dialogue_for_all_combat_situations(self):
        metadata = {
            "name": "spell.py",
            "extension": ".py",
            "size_bytes": 5_000,
        }

        test_cases = {
            situations.ATTACK: library.CLASS_TRAIT_COMBAT_DIALOGUE["Mage"]["attack"]["script"],
            situations.DAMAGE: library.CLASS_TRAIT_COMBAT_DIALOGUE["Mage"]["damage"]["script"],
            situations.LOW_HEALTH: library.CLASS_TRAIT_COMBAT_DIALOGUE["Mage"]["low_health"]["script"],
            situations.DODGE: library.CLASS_TRAIT_COMBAT_DIALOGUE["Mage"]["dodge"]["script"],
        }

        for situation, expected_lines in test_cases.items():
            with self.subTest(situation=situation):
                for _ in range(20):
                    dialogue = nlg.generate_dialogue(
                        metadata,
                        situation,
                        character_class="Mage",
                    )

                    self.assertIn(dialogue, expected_lines)

    def test_trait_dialogue_for_all_combat_situations(self):
        metadata = {
            "name": "large_file.bin",
            "extension": ".bin",
            "size_bytes": 150_000_000,
        }

        test_cases = {
            situations.ATTACK: library.TRAIT_COMBAT_DIALOGUE["attack"]["large"],
            situations.DAMAGE: library.TRAIT_COMBAT_DIALOGUE["damage"]["large"],
            situations.LOW_HEALTH: library.TRAIT_COMBAT_DIALOGUE["low_health"]["large"],
            situations.DODGE: library.TRAIT_COMBAT_DIALOGUE["dodge"]["large"],
        }

        for situation, expected_lines in test_cases.items():
            with self.subTest(situation=situation):
                for _ in range(20):
                    dialogue = nlg.generate_dialogue(
                        metadata,
                        situation,
                        character_class="Unknown",
                    )

                    self.assertIn(dialogue, expected_lines)

    
    def test_trait_dialogue_is_used_when_no_class_trait_match(self):
        metadata = {
            "name": "large_file.bin",
            "extension": ".bin",
            "size_bytes": 150_000_000,
        }

        expected_lines = library.TRAIT_COMBAT_DIALOGUE["attack"]["large"]

        for _ in range(20):
            dialogue = nlg.generate_dialogue(
                metadata,
                situations.ATTACK,
                character_class="Mage",
            )

            self.assertIn(dialogue, expected_lines)

    def test_generic_dialogue_is_used_when_no_other_match(self):
        metadata = {
            "name": "unknown.bin",
            "extension": ".bin",
            "size_bytes": 500,
        }

        expected_lines = library.ATTACKS

        for _ in range(20):
            dialogue = nlg.generate_dialogue(
                metadata,
                situations.ATTACK,
                character_class="Unknown",
            )

            self.assertIn(dialogue, expected_lines)


class TestRecruitmentDialogue(unittest.TestCase):

    def test_recruitment_offer_for_all_classes(self):
        for character_class in ["Barbarian", "Mage", "Rogue"]:
            with self.subTest(character_class=character_class):
                for _ in range(20):
                    dialogue = nlg.generate_dialogue(
                        {},
                        situations.RECRUITMENT_OFFER,
                        character_class=character_class,
                    )

                    self.assertIn(
                        dialogue,
                        library.CLASS_RECRUITMENT_OFFERS[character_class]
                    )

    def test_generic_recruitment_offer_without_class(self):
        for _ in range(20):
            dialogue = nlg.generate_dialogue(
                {},
                situations.RECRUITMENT_OFFER,
            )

            self.assertIn(dialogue, library.RECRUITMENT_OFFERS)

    def test_recruitment_response_uses_metadata_trait(self):
        metadata = {
            "name": "helper.py",
            "extension": ".py",
            "size_bytes": 5_000,
        }

        for _ in range(20):
            dialogue = nlg.generate_dialogue(
                metadata,
                situations.RECRUITMENT_RESPONSE,
                character_class="Mage",
            )

            self.assertIn(
                dialogue,
                library.TRAIT_RECRUITMENT_RESPONSES["script"]
            )

    def test_recruitment_response_uses_class_fallback(self):
        metadata = {
            "name": "notes.txt",
            "extension": ".txt",
            "size_bytes": 5_000_000,
        }

        for _ in range(20):
            dialogue = nlg.generate_dialogue(
                metadata,
                situations.RECRUITMENT_RESPONSE,
                character_class="Mage",
            )

            self.assertIn(
                dialogue,
                library.CLASS_RECRUITMENT_RESPONSES["Mage"]
            )

    def test_generic_recruitment_response_fallback(self):
        metadata = {
            "name": "notes.txt",
            "extension": ".txt",
            "size_bytes": 5_000_000,
        }

        for _ in range(20):
            dialogue = nlg.generate_dialogue(
                metadata,
                situations.RECRUITMENT_RESPONSE,
                character_class="Unknown",
            )

            self.assertIn(
                dialogue,
                library.RECRUITMENT_RESPONSES
            )

    def test_recruitment_response_for_all_classes(self):
        metadata = {
            "name": "notes.txt",
            "extension": ".txt",
            "size_bytes": 5_000_000,
        }

        for character_class in ["Barbarian", "Mage", "Rogue"]:
            with self.subTest(character_class=character_class):
                for _ in range(20):
                    dialogue = nlg.generate_dialogue(
                        metadata,
                        situations.RECRUITMENT_RESPONSE,
                        character_class=character_class,
                    )

                    self.assertIn(
                        dialogue,
                        library.CLASS_RECRUITMENT_RESPONSES[character_class]
                    )


class TestRecruitmentRefusal(unittest.TestCase):
    def test_refusal_uses_class_lines(self):
        for _ in range(20):
            line = nlg.generate_dialogue({}, situations.RECRUITMENT_REFUSAL, character_class="Rogue")
            self.assertIn(line, library.CLASS_RECRUITMENT_REFUSALS["Rogue"])

    def test_refusal_falls_back_to_generic_lines(self):
        line = nlg.generate_dialogue({}, situations.RECRUITMENT_REFUSAL)
        self.assertIn(line, library.RECRUITMENT_REFUSALS)


class TestNewDialogueSituations(unittest.TestCase):
    """Tests for the new boss, Recycle Bin, NPC, team, and skill dialogue."""

    def test_new_dialogue_situations_use_correct_library_sections(self):
        test_cases = {
            situations.BOSS_INTRO: library.BOSS_INTRO,
            situations.BOSS_DEFEAT: library.BOSS_DEFEAT,
            situations.RECYCLE_BIN_INTRO: library.RECYCLE_BIN_INTRO,
            situations.RECYCLE_BIN_TAUNT: library.RECYCLE_BIN_TAUNTS,
            situations.RECYCLE_BIN_LOW_HEALTH: library.RECYCLE_BIN_LOW_HEALTH,
            situations.RECYCLE_BIN_DEFEAT: library.RECYCLE_BIN_DEFEAT,
            situations.TEACHER_GREETING: library.TEACHER_GREETINGS,
            situations.SHOPKEEPER_GREETING: library.SHOPKEEPER_GREETINGS,
            situations.FILE_FOR_HIRE_GREETING: library.FILE_FOR_HIRE_GREETINGS,
            situations.TEAMMATE_LEAVING: library.TEAMMATE_LEAVING,
            situations.TEAMMATE_LEARN_SKILL: library.TEAMMATE_LEARN_SKILL,
            situations.ALLY_KNOCKED_OUT: library.ALLY_KNOCKED_OUT,
        }

        for situation, expected_lines in test_cases.items():
            with self.subTest(situation=situation):
                for _ in range(20):
                    dialogue = nlg.generate_dialogue(
                        situation=situation
                    )

                    self.assertIn(dialogue, expected_lines)

    def test_skill_callouts_for_all_skills(self):
        for skill_key, expected_lines in library.SKILL_CALLOUTS.items():
            with self.subTest(skill=skill_key):
                for _ in range(20):
                    dialogue = nlg.generate_dialogue(
                        situation=situations.SKILL_CALLOUT,
                        skill_key=skill_key,
                        actor="TestFile",
                        target="EnemyFile",
                    )

                    self.assertIsInstance(dialogue, str)
                    self.assertTrue(dialogue.strip())
                    self.assertIn(
                        dialogue,
                        [
                            line.format(actor="TestFile", target="EnemyFile")
                            for line in expected_lines
                        ],
                    )

    def test_skill_callout_unknown_skill_uses_fallback(self):
        dialogue = nlg.generate_dialogue(
            situation=situations.SKILL_CALLOUT,
            skill_key="unknown_skill",
            actor="TestFile",
            target="EnemyFile",
        )

        self.assertEqual(dialogue, "TestFile used unknown_skill!")

    def test_skill_callout_replaces_target_placeholder(self):
        dialogue = nlg.generate_skill_callout(
            "flash_photo",
            "TestFile",
            "EnemyFile",
        )

        self.assertNotIn("{target}", dialogue)
        self.assertNotIn("{actor}", dialogue)

    def test_new_dialogue_library_sections_are_not_empty(self):
        sections = [
            library.BOSS_INTRO,
            library.BOSS_DEFEAT,
            library.RECYCLE_BIN_INTRO,
            library.RECYCLE_BIN_TAUNTS,
            library.RECYCLE_BIN_LOW_HEALTH,
            library.RECYCLE_BIN_DEFEAT,
            library.TEACHER_GREETINGS,
            library.SHOPKEEPER_GREETINGS,
            library.FILE_FOR_HIRE_GREETINGS,
            library.TEAMMATE_LEAVING,
            library.TEAMMATE_LEARN_SKILL,
            library.ALLY_KNOCKED_OUT,
        ]

        for section in sections:
            with self.subTest(section=section):
                self.assertTrue(section)
                self.assertTrue(all(
                    isinstance(line, str) and line.strip()
                    for line in section
                ))

    def test_skill_callout_library_covers_all_sixteen_skills(self):
        expected_skills = {
            "buffering_barrage",
            "flash_photo",
            "bass_drop",
            "track_changes",
            "read_only",
            "div_zero",
            "keynote",
            "wall_of_text",
            "execute",
            "zip_bomb",
            "infinite_loop",
            "corrupt",
            "empty_bin",
            "overwrite",
            "defragment",
            "backstab",
        }

        self.assertEqual(
            set(library.SKILL_CALLOUTS.keys()),
            expected_skills,
        )

    def test_skill_callout_lines_are_not_empty(self):
        for skill_key, lines in library.SKILL_CALLOUTS.items():
            with self.subTest(skill=skill_key):
                self.assertTrue(lines)
                self.assertTrue(all(
                    isinstance(line, str) and line.strip()
                    for line in lines
                ))

if __name__ == "__main__":
    unittest.main()
