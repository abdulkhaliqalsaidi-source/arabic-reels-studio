import os
import unittest

from allskill_core.arabic_tts import (
    OPTIMAL_ARABIC_ELEVENLABS_SETTINGS,
    apply_auto_tashkeel,
    audit_arabic_tts_text,
    clean_arabic_tts,
    int_to_arabic_words,
    prepare_arabic_speech,
    verbalize_arabic_numbers,
)


class ArabicTTSTests(unittest.TestCase):
    def test_clean_arabic_tts_backwards_compatible(self):
        self.assertEqual(clean_arabic_tts("أكثر من 12% كاش اليوم."), "أكثر من 12 بالمئة نقداً اليوم.")
        # Authentic Arabic waqf strips final tanween at pause/end of sentence
        self.assertEqual(clean_arabic_tts("خـــصم *20%* كاش"), "خصم 20 بالمئة نقدا")

    def test_verbalize_numbers_currencies_units_and_ranges(self):
        self.assertEqual(int_to_arabic_words(0), "صِفْر")
        self.assertIn("أَلْفَان", int_to_arabic_words(2026))
        self.assertIn("بِالْمِئَة", verbalize_arabic_numbers("12.5%"))
        self.assertIn("دُولَار", verbalize_arabic_numbers("$100"))
        self.assertIn("كِيلُومِتْر", verbalize_arabic_numbers("29 كم"))
        self.assertIn("إِلَى", verbalize_arabic_numbers("5-10"))
        # Eastern Arabic-Indic digits supported too
        self.assertIn("خَمْسُون", verbalize_arabic_numbers("٥٠%"))

    def test_extended_phonetics_and_custom_dictionary(self):
        out = prepare_arabic_speech("الواي فاي في Vue.js وAI و4K رائع جداً!")
        self.assertIn("وَايْ فَايْ", out)
        self.assertIn("فْيُو جِي إِس", out)
        self.assertIn("الذَّكَاء الاِصْطِنَاعِي", out)
        self.assertIn("فُور كِي", out)
        # Final tanween stripped at pause/punctuation (waqf rule) while keeping shadda/fatha inside word
        self.assertIn("جِدّا!", out)
        # Custom repo pronunciation_ar.json loaded automatically
        self.assertIn("رِيلْز", prepare_arabic_speech("فيديو ريلز احترافي"))

    def test_auto_tashkeel_never_overwrites_manual_diacritics(self):
        manual = "الْيَمَنِ السَّعِيدِ"
        out = apply_auto_tashkeel(manual)
        self.assertEqual(out, manual)
        auto = apply_auto_tashkeel("باب المندب ومضيق هرمز")
        self.assertIn("الْمَنْدَب", auto)
        self.assertIn("هُرْمُز", auto)

    def test_waqf_pause_stripping_and_audit(self):
        out = prepare_arabic_speech("مَضِيقُ هُرْمُزَ، 12%... مَاذَا؟!")
        self.assertNotIn("؟!", out)
        self.assertIn("بِالْمِئَة", out)
        report = audit_arabic_tts_text("هذا نص طويل فيه 2026 وكلمة Test بدون تشكيل")
        self.assertFalse(report["ready"])
        self.assertTrue(report["raw_digits"])
        self.assertTrue(report["latin_tokens"])

    def test_optimal_elevenlabs_settings(self):
        self.assertLessEqual(float(OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["style"]), 0.15)
        self.assertGreaterEqual(float(OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["similarity_boost"]), 0.75)
        self.assertTrue(OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["use_speaker_boost"])


if __name__ == "__main__":
    unittest.main()
