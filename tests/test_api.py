import io
import os.path
import re
import string
import tempfile
import unittest
from pathlib import Path

import tesserocr

try:
    from PIL import Image

    pil_installed = True
except ImportError:
    pil_installed = False


def version_to_int(version):
    subversion = None
    subtrahend = 0
    # Subtracts a certain amount from the version number to differentiate
    # between alpha, beta and release versions.
    if "alpha" in version:
        version_split = version.split("alpha")
        subversion = version_split[1]
        subtrahend = 2
    elif "beta" in version:
        version_split = version.split("beta")
        subversion = version_split[1]
        subtrahend = 1
    version = re.search(r"((?:\d+\.)+\d+)", version).group()
    # Split the groups on ".", take only the first one, and print each
    # group with leading 0 if needed. To be safe, also handle cases where
    # an extra group is added to the version string, or if one or two
    # groups are dropped.
    version_groups = (version.split(".") + [0, 0])[:3]
    version_str = "{:02}{:02}{:02}".format(*map(int, version_groups))
    version_str = str((int(version_str, 10) - subtrahend))
    # Adds a 2 digit subversion number for the subversionrelease.
    subversion_str = "00"
    if subversion is not None and subversion != "":
        subversion = re.search(r"(?:\d+)", subversion).group()
        subversion_groups = (subversion.split("-") + [0, 0])[:1]
        subversion_str = "{:02}".format(*map(int, subversion_groups))
    version_str += subversion_str
    return int(version_str, 16)


_TESSERACT_VERSION = version_to_int(tesserocr.PyTessBaseAPI.Version())


class TestTessBaseApi(unittest.TestCase):

    _test_dir = os.path.abspath(os.path.dirname(__file__))
    _config_file = os.path.join(_test_dir, "box.train")
    _image_file = os.path.join(_test_dir, "eurotext.png")

    def setUp(self):
        if pil_installed:
            with open(self._image_file, "rb") as f:
                self._image = Image.open(f)
                self._image.load()
        self._api = tesserocr.PyTessBaseAPI(init=True)

    def tearDown(self):
        if pil_installed:
            self._image.close()
        self._api.End()

    def test_context_manager(self):
        """Test context manager behavior"""
        with self._api as api:
            self.assertIs(api, self._api)
            api.SetImageFile(self._image_file)
            self.assertEqual(api.GetUTF8Text(), self._api.GetUTF8Text())
        # assert api has Ended
        self.assertRaises(RuntimeError, self._api.GetUTF8Text)

    def test_init_full(self):
        """Test InitFull."""
        # check default settings
        self.assertEqual(self._api.GetVariableAsString("file_type"), ".tif")
        self.assertEqual(self._api.GetVariableAsString("edges_childarea"), "0.5")
        # use box.train config variables
        configs = [self._config_file]
        # change edges_childarea
        vars_ = {"edges_childarea": "0.7"}
        self._api.End()
        self._api.InitFull(configs=configs, variables=vars_)
        # assert file_type from box.train and custom edges_childarea
        self.assertEqual(self._api.GetVariableAsString("file_type"), ".bl")
        self.assertEqual(self._api.GetVariableAsString("edges_childarea"), "0.7")
        # reset back to default
        self._api.End()
        self._api.Init()

    def test_multiple_configs(self):
        """Both initialization paths own encoded filenames, not the caller's list."""
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.conf"
            second = Path(directory) / "second.conf"
            first.write_text("tessedit_char_whitelist abc\n", encoding="utf-8")
            second.write_text("tessedit_char_blacklist xyz\n", encoding="utf-8")

            class MutatingPath(str):
                def encode(self, encoding="utf-8", errors="strict"):
                    configs.clear()
                    return super().encode(encoding, errors)

            for encode in (str, os.fsencode, MutatingPath):
                for init_full in (False, True):
                    with self.subTest(encode=encode, init_full=init_full):
                        configs = [encode(str(first)), encode(str(second))]
                        with tesserocr.PyTessBaseAPI(
                            init=not init_full,
                            configs=None if init_full else configs,
                        ) as api:
                            if init_full:
                                api.InitFull(configs=configs)
                            self.assertEqual(api.GetStringVariable("tessedit_char_whitelist"), "abc")
                            self.assertEqual(api.GetStringVariable("tessedit_char_blacklist"), "xyz")
                        if encode is MutatingPath:
                            self.assertEqual(configs, [])

    def test_invalid_configs(self):
        for configs in ([object()], ["unused.conf", object()]):
            with self.subTest(configs=configs):
                with self.assertRaises(TypeError):
                    tesserocr.PyTessBaseAPI(configs=configs)
                with self.assertRaises(TypeError):
                    self._api.InitFull(configs=configs)
        self._api.Init()

    def test_init(self):
        """Test Init calls with different lang and oem."""
        self._api.Init(lang="eng+osd")
        self.assertEqual(self._api.GetInitLanguagesAsString(), "eng+osd")
        self._api.Init(lang="eng")
        self.assertEqual(self._api.GetInitLanguagesAsString(), "eng")
        self._api.Init(oem=tesserocr.OEM.TESSERACT_ONLY)
        self.assertEqual(self._api.oem(), tesserocr.OEM.TESSERACT_ONLY)

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_image(self):
        """Test SetImage and GetUTF8Text."""
        self._api.SetImage(self._image)
        text = self._api.GetUTF8Text()
        self.assertIn("quick", text)
        text2 = tesserocr.image_to_text(self._image)
        self.assertEqual(text, text2)

    def test_image_file(self):
        """Test SetImageFile and GetUTF8Text."""
        self._api.SetImageFile(self._image_file)
        text = self._api.GetUTF8Text()
        self.assertIn("quick", text)
        text2 = tesserocr.file_to_text(self._image_file)
        self.assertEqual(text, text2)

    def test_get_utf8_text_preserves_results(self):
        """Reading cached text must not recognize again or invalidate iterators."""
        self._api.SetImageFile(self._image_file)
        self._api.AnalyseLayout()
        text = self._api.GetUTF8Text()
        self.assertIn("quick", text)
        iterator = self._api.GetIterator()
        self.assertEqual(self._api.GetUTF8Text(), text)
        self.assertEqual(iterator.GetUTF8Text(tesserocr.RIL.WORD), "The")

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_set_image_jpeg(self):
        """Test that SetImage reads a JPEG image like SetImageFile."""

        def results():
            self._api.Recognize()
            word = self._api.GetIterator().WordFontAttributes()
            lines = self._api.GetTextlines(raw_image=True)
            return word["pointsize"], [line[0].convert("L").tobytes() for line in lines]

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "eurotext.jpg")
            self._image.convert("L").save(path, quality=95, dpi=(300, 300))
            self._api.SetImageFile(path)
            expected_size, expected_lines = results()
            with Image.open(path) as image:
                self._api.SetImage(image)
                size, lines = results()
        self.assertEqual(size, expected_size)
        self.assertTrue(lines == expected_lines, "line images differ")

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_set_image_jpeg_tiff(self):
        """Test that SetImage does not compress a JPEG TIFF image again."""

        def lines(image):
            self._api.SetImage(image)
            self._api.Recognize()
            found = self._api.GetTextlines(raw_image=True)
            return [line[0].convert("L").tobytes() for line in found]

        buffer = io.BytesIO()
        self._image.convert("L").save(buffer, "TIFF", compression="jpeg")
        with Image.open(buffer) as image:
            self.assertTrue(lines(image) == lines(image.copy()), "line images differ")

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_set_image_unreadable_format(self):
        """Test SetImage with a format that Leptonica cannot read."""
        buffer = io.BytesIO()
        self._image.save(buffer, "TGA")
        with Image.open(buffer) as image:
            self._api.SetImage(image)
        self.assertIn("quick", self._api.GetUTF8Text())

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_set_image_cmyk(self):
        """Test SetImage with a CMYK image that has no file format."""
        self._api.SetImage(self._image.convert("CMYK"))
        self.assertIn("quick", self._api.GetUTF8Text())

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_thresholded_image(self):
        """Test GetThresholdedImage and GetThresholdedImageScaleFactor."""
        orig_size = self._image.size
        self._api.SetImage(self._image)
        image = self._api.GetThresholdedImage()
        self.assertIsNot(image, None)
        self.assertIsInstance(image, Image.Image)
        self.assertEqual(image.size, orig_size)
        self.assertEqual(self._api.GetThresholdedImageScaleFactor(), 1)

    def test_page_seg_mode(self):
        """Test SetPageSegMode and GetPageSegMode."""
        self._api.SetPageSegMode(tesserocr.PSM.SINGLE_WORD)
        self.assertEqual(self._api.GetPageSegMode(), tesserocr.PSM.SINGLE_WORD)
        self._api.SetPageSegMode(tesserocr.PSM.AUTO)
        self.assertEqual(self._api.GetPageSegMode(), tesserocr.PSM.AUTO)

    def test_data_path(self):
        """Test GetDatapath and Init with an invalid data path."""
        path = self._api.GetDatapath()
        self._api.End()
        self.assertRaises(
            RuntimeError, self._api.Init, path=(self._test_dir + os.path.sep)
        )  # no tessdata
        if _TESSERACT_VERSION >= 0x3999800:
            new_path = path
        else:
            new_path = os.path.abspath(os.path.join(path, os.path.pardir)) + os.path.sep
        self._api.End()
        self._api.Init(new_path)
        self.assertEqual(self._api.GetDatapath(), path)

    def test_langs(self):
        """Test get langs methods."""
        self._api.Init(lang="eng")
        lang = self._api.GetInitLanguagesAsString()
        self.assertEqual(lang, "eng")
        langs = self._api.GetLoadedLanguages()
        self.assertEqual(langs, ["eng"])
        self.assertIn("eng", self._api.GetAvailableLanguages())

    def test_variables(self):
        """Test SetVariable and GetVariableAsString."""
        self._api.SetVariable("debug_file", "/dev/null")
        self.assertEqual(self._api.GetVariableAsString("debug_file"), "/dev/null")

    @unittest.skipIf(
        0x3999800 <= _TESSERACT_VERSION < 0x5000000,
        "tesseract 4.x LSTM does not reliably honor tessedit_char_whitelist",
    )
    def test_char_whitelist(self):
        """Test restricting recognition to a character whitelist (see README)."""
        self.assertTrue(self._api.SetVariable("tessedit_char_whitelist", "0123456789"))
        self.assertEqual(self._api.GetStringVariable("tessedit_char_whitelist"), "0123456789")
        self._api.SetImageFile(self._image_file)
        text = self._api.GetUTF8Text()
        self.assertTrue(text.strip())
        allowed = set("0123456789") | set(string.whitespace)
        self.assertTrue(set(text) <= allowed, repr(text))

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_rectangle(self):
        """Test SetRectangle."""
        self._api.SetImage(self._image)
        self._api.SetRectangle(0, 0, 100, 43)
        thresh = self._api.GetThresholdedImage()
        self.assertEqual(thresh.size, (100, 43))

    def test_word_confidences(self):
        """Test AllWordConfidences and MapWordConfidences."""
        self._api.SetImageFile(self._image_file)
        words = self._api.AllWords()
        self.assertEqual(words, [])
        self._api.Recognize()
        words = self._api.AllWords()
        confidences = self._api.AllWordConfidences()
        self.assertEqual(len(words), len(confidences))
        mapped_confidences = self._api.MapWordConfidences()
        self.assertEqual([v[0] for v in mapped_confidences], words)
        self.assertEqual([v[1] for v in mapped_confidences], confidences)

    @unittest.skipIf(_TESSERACT_VERSION < 0x4000000, "tesseract < 4")
    def test_LSTM_choices(self):
        """Test GetBestLSTMSymbolChoices."""
        self._api.SetVariable("lstm_choice_mode", "2")
        self._api.SetImageFile(self._image_file)
        self._api.Recognize()
        LSTM_choices = self._api.GetBestLSTMSymbolChoices()
        words = self._api.AllWords()
        self.assertEqual(len(words), len(LSTM_choices))
        self.assertGreater(len(words), 0)

        iterator = self._api.GetIterator()
        level = tesserocr.RIL.WORD
        iterator_choices = []
        for word in tesserocr.iterate_level(iterator, level):
            iterator_choices.append(word.GetBestLSTMSymbolChoices())
        self.assertEqual(LSTM_choices, iterator_choices)

        # Empty per-word or per-timestep lists are valid and are skipped by iteration.
        # The fixture must still yield at least one alternative.
        inspected = 0
        for choices in (LSTM_choices, iterator_choices):
            self.assertIsInstance(choices, list)
            for word_choices in choices:
                self.assertIsInstance(word_choices, list)
                for timestep in word_choices:
                    self.assertIsInstance(timestep, list)
                    for alternative in timestep:
                        self.assertIsInstance(alternative, tuple)
                        self.assertEqual(len(alternative), 2)
                        symbol, score = alternative
                        self.assertIsInstance(symbol, str)
                        self.assertIsInstance(score, float)
                        inspected += 1
        self.assertGreater(inspected, 0)

    @unittest.skipIf(_TESSERACT_VERSION < 0x4000000, "tesseract < 4")
    def test_result_iterator(self):
        """Test result iterator."""
        self._api.SetImageFile(self._image_file)
        self._api.Recognize()
        it = self._api.GetIterator()
        level = tesserocr.RIL.WORD
        for i, w in enumerate(tesserocr.iterate_level(it, level)):
            text = w.GetUTF8Text(level)
            blanks = w.BlanksBeforeWord()
            if i == 0:
                self.assertEqual(text, "The")
                self.assertEqual(blanks, 0)
            elif i == 1:
                self.assertEqual(text, "(quick)")
                self.assertEqual(blanks, 1)
            else:
                break

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_choice_iterator_without_word(self):
        """Test GetChoiceIterator when the iterator is not on a word.

        Tesseract aborts the whole process if a choice iterator is requested
        without a current word, so this must return ``None`` instead.
        """
        self._api.SetImage(Image.new("RGB", (100, 100), (255, 255, 255)))
        self._api.Recognize()
        it = self._api.GetIterator()
        for _ in tesserocr.iterate_level(it, tesserocr.RIL.SYMBOL):
            self.assertIsNone(it.GetChoiceIterator())

    def test_choice_iterator(self):
        """Test GetChoiceIterator on a recognized symbol."""
        self._api.SetImageFile(self._image_file)
        self._api.Recognize()
        it = self._api.GetIterator()
        choices = it.GetChoiceIterator()
        self.assertIsNotNone(choices)
        self.assertEqual(choices.GetUTF8Text(), "T")

    def test_detect_os(self):
        """Test DetectOS and DetectOrientationScript (tesseract v4+)."""
        self._api.SetPageSegMode(tesserocr.PSM.OSD_ONLY)
        self._api.SetImageFile(self._image_file)
        orientation = self._api.DetectOS()
        all(
            self.assertIn(k, orientation)
            for k in ["sconfidence", "oconfidence", "script", "orientation"]
        )
        self.assertEqual(orientation["orientation"], 0)
        # this is sorted alphabetically!
        languages = tesserocr.get_languages()[1]
        self.assertLess(orientation["script"], len(languages))
        # therefore does not work
        # script_name = languages[orientation["script"]]
        # self.assertEqual(script_name, 'Latin') # cannot test: not reliable
        if _TESSERACT_VERSION >= 0x3999800:
            orientation = self._api.DetectOrientationScript()
            all(
                self.assertIn(k, orientation)
                for k in ["orient_deg", "orient_conf", "script_name", "script_conf"]
            )
            self.assertEqual(orientation["orient_deg"], 0)
            self.assertEqual(orientation["script_name"], "Latin")

    def test_clear(self):
        """Test Clear."""
        self._api.SetImageFile(self._image_file)
        self._api.GetUTF8Text()
        self._api.Clear()
        self.assertRaises(RuntimeError, self._api.GetUTF8Text)

    def test_end(self):
        """Test End."""
        self._api.End()
        self._api.SetImageFile(self._image_file)
        self.assertRaises(RuntimeError, self._api.GetUTF8Text)

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_empty_getcomponents(self):
        self._api.Init()
        image = Image.new("RGB", (100, 100), (1, 1, 1))
        self._api.SetImage(image)
        result = self._api.GetComponentImages(tesserocr.RIL.TEXTLINE, True)
        # Test if empty
        self.assertFalse(result)

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_empty_small_getcomponents(self):
        self._api.Init()
        image = Image.new("RGB", (1, 1), (1, 1, 1))
        self._api.SetImage(image)
        result = self._api.GetComponentImages(tesserocr.RIL.TEXTLINE, True)
        # Test if empty
        self.assertFalse(result)

    @unittest.skipIf(not pil_installed, "Pillow not installed")
    def test_layout_getcomponents(self):
        self._api.Init()
        self._api.SetImageFile(self._image_file)
        result = self._api.GetComponentImages(tesserocr.RIL.BLOCK, True)
        # Test if not empty
        self.assertTrue(result)
        _, xywh, _, _ = result[0]  # bbox of largest
        self.assertIn("w", xywh)
        self.assertIn("h", xywh)
        area = xywh["w"] * xywh["h"]
        # Test if the largest block is quite large
        self.assertGreater(area, 400000)

    def test_layout_boundingbox(self):
        self._api.Init()
        self._api.SetImageFile(self._image_file)
        layout = self._api.AnalyseLayout()
        # Test if not empty
        self.assertTrue(layout)
        self.assertFalse(layout.Empty(tesserocr.RIL.BLOCK))
        result = layout.BoundingBox(tesserocr.RIL.BLOCK)  # bbox of largest
        self.assertIsNot(result, None)
        x0, y0, x1, y1 = result
        area = (x1 - x0) * (y1 - y0)
        # Test if the largest block is quite large
        self.assertGreater(area, 400000)

    def test_layout_blockpolygon(self):
        self._api.Init()
        self._api.SetImageFile(self._image_file)
        layout = self._api.AnalyseLayout()
        # Test if not empty
        self.assertTrue(layout)
        self.assertFalse(layout.Empty(tesserocr.RIL.BLOCK))
        result = layout.BlockPolygon()  # polygon of largest
        # Test if not empty
        self.assertIsNot(result, None)
        # Test there are at least 4 contour points
        self.assertGreaterEqual(len(result), 4)
        xs, ys = zip(*result)
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        area = (x1 - x0) * (y1 - y0)
        # Test if the largest block is quite large
        self.assertGreater(area, 400000)

    def test_recognize(self):
        """Test Recognize with and without timeout."""
        self._api.SetImageFile(self._image_file)
        # timeout after 1 milliseconds (likely)
        res = self._api.Recognize(1)
        self.assertFalse(res)
        self._api.SetImageFile(self._image_file)
        # timeout after 10 seconds (unlikely)
        res = self._api.Recognize(10000)
        self.assertTrue(res)
        self._api.SetImageFile(self._image_file)
        # no timeout
        res = self._api.Recognize()
        self.assertTrue(res)

    @unittest.skipIf(_TESSERACT_VERSION < 0x3040100, "tesseract < 4")
    def test_row_attributes(self):
        self._api.SetImageFile(self._image_file)
        self._api.Recognize()
        it = self._api.GetIterator()
        attrs = it.RowAttributes()
        self.assertIsInstance(attrs["row_height"], float)
        self.assertIsInstance(attrs["ascenders"], float)
        self.assertIsInstance(attrs["descenders"], float)


if __name__ == "__main__":
    unittest.main()
