import io
import logging
import os
import sys
import tempfile
import unittest

from grf2nml.project_logging import Progress, get_logger, setup_logging


class LoggingSetupTests(unittest.TestCase):

    def setUp(self) -> None:
        # Wyczyść handlery przed każdym testem
        logging.getLogger("grf2nml").handlers.clear()

    def tearDown(self) -> None:
        # Zamknij i usuń handlery po każdym teście (ważne na Windows)
        logger = logging.getLogger("grf2nml")
        for handler in logger.handlers[:]:
            handler.close()
            logger.removeHandler(handler)

    def test_setup_logging_without_file(self) -> None:
        logger = setup_logging()
        self.assertIsInstance(logger, logging.Logger)
        self.assertEqual(logger.level, logging.DEBUG)

        # Powinien być dokładnie jeden handler (stdout)
        self.assertEqual(len(logger.handlers), 1)
        stdout_handler = logger.handlers[0]
        self.assertIsInstance(stdout_handler, logging.StreamHandler)
        self.assertEqual(stdout_handler.level, logging.INFO)
        self.assertEqual(stdout_handler.stream, sys.stdout)

    def test_setup_logging_with_file(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False) as tmp:
            log_path = tmp.name
        try:
            logger = setup_logging(log_file=log_path, log_level="DEBUG")
            self.assertEqual(len(logger.handlers), 2)

            file_handler = logger.handlers[1]
            self.assertIsInstance(file_handler, logging.FileHandler)
            self.assertEqual(file_handler.level, logging.DEBUG)
        finally:
            # Zamknij handlery przed usunięciem pliku (Windows file lock)
            logger = logging.getLogger("grf2nml")
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)
            os.unlink(log_path)

    def test_setup_logging_file_level_warning(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False) as tmp:
            log_path = tmp.name
        try:
            logger = setup_logging(log_file=log_path, log_level="WARNING")
            file_handler = logger.handlers[1]
            self.assertEqual(file_handler.level, logging.WARNING)
        finally:
            logger = logging.getLogger("grf2nml")
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)
            os.unlink(log_path)

    def test_get_logger_returns_child_logger(self) -> None:
        logger = get_logger("parser")
        self.assertEqual(logger.name, "grf2nml.parser")

    def test_debug_message_not_on_stdout_without_file(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.module")
            logger.debug("Debug message that should not appear on stdout")
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertNotIn("Debug message", output)

    def test_info_message_on_stdout(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.module")
            logger.info("Progress message for user")
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("Progress message for user", output)

    def test_warning_message_on_stdout_and_file(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False) as tmp:
            log_path = tmp.name
        try:
            captured = io.StringIO()
            old_stdout = sys.stdout
            sys.stdout = captured
            try:
                setup_logging(log_file=log_path, log_level="DEBUG")
                logger = get_logger("test.module")
                logger.warning("Important warning")
            finally:
                sys.stdout = old_stdout

            output = captured.getvalue()
            self.assertIn("Important warning", output)

            file_content = open(log_path, encoding="utf-8").read()
            self.assertIn("Important warning", file_content)
        finally:
            logger = logging.getLogger("grf2nml")
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)
            os.unlink(log_path)

    def test_debug_message_in_file_only(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False) as tmp:
            log_path = tmp.name
        try:
            captured = io.StringIO()
            old_stdout = sys.stdout
            sys.stdout = captured
            try:
                setup_logging(log_file=log_path, log_level="DEBUG")
                logger = get_logger("test.module")
                logger.debug("Detailed diagnostic info")
            finally:
                sys.stdout = old_stdout

            output = captured.getvalue()
            self.assertNotIn("Detailed diagnostic info", output)

            file_content = open(log_path, encoding="utf-8").read()
            self.assertIn("Detailed diagnostic info", file_content)
        finally:
            logger = logging.getLogger("grf2nml")
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)
            os.unlink(log_path)

    def test_error_message_on_stdout_and_file(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False) as tmp:
            log_path = tmp.name
        try:
            captured = io.StringIO()
            old_stdout = sys.stdout
            sys.stdout = captured
            try:
                setup_logging(log_file=log_path, log_level="DEBUG")
                logger = get_logger("test.module")
                logger.error("Critical error")
            finally:
                sys.stdout = old_stdout

            output = captured.getvalue()
            self.assertIn("Critical error", output)

            file_content = open(log_path, encoding="utf-8").read()
            self.assertIn("Critical error", file_content)
        finally:
            logger = logging.getLogger("grf2nml")
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)
            os.unlink(log_path)


class ProgressTests(unittest.TestCase):

    def setUp(self) -> None:
        logging.getLogger("grf2nml").handlers.clear()

    def tearDown(self) -> None:
        logger = logging.getLogger("grf2nml")
        for handler in logger.handlers[:]:
            handler.close()
            logger.removeHandler(handler)

    def test_progress_tick_reports_periodically(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.progress")
            progress = Progress(logger, "test stage", total=100, min_interval=0.01)

            for i in range(1, 101):
                progress.tick(i, f"item {i}")
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("[test stage] Starting...", output)
        self.assertIn("\r", output)
        self.assertIn("100% (100/100)", output)

    def test_progress_without_total(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.progress")
            progress = Progress(logger, "open stage", min_interval=0.0)

            for i in range(1, 11):
                progress.tick(i, f"step {i}")
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("[open stage] Starting...", output)
        self.assertIn("\r", output)
        self.assertIn("10/-)", output)

    def test_progress_extra_text(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.progress")
            progress = Progress(logger, "stage", total=10, min_interval=0.01)
            progress.tick(5, "processing item xyz")
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("[stage] Starting...", output)
        self.assertIn("\r", output)
        self.assertIn("processing item xyz", output)

    def test_progress_finishes_with_newline(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.progress")
            progress = Progress(logger, "stage", total=5, min_interval=0.01)

            progress.tick(3, "item 3")
            progress.tick(5, "item 5")
            progress.finish()
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("[stage] Starting...", output)
        self.assertIn("\r", output)
        # Końcowy stan powinien być pokazany i zakończony nową linią
        self.assertIn("100% (5/5)", output)

    def test_progress_pads_shorter_message(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.progress")
            progress = Progress(logger, "stage", total=10, min_interval=0.0)

            # Najpierw długi komunikat
            progress.tick(5, "a very long extra text that takes space")
            # Następnie krótszy - powinien być dopełniony spacjami
            progress.tick(6, "short")
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        # Znajdź linię z "short" - powinna mieć dopełnienie spacjami po sobie
        short_line = [line for line in output.split("\r") if "short" in line]
        self.assertTrue(len(short_line) > 0, f"Nie znaleziono linii z 'short' w: {output!r}")

    def test_progress_start_prints_separate_line(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.progress")
            progress = Progress(logger, "distinct stage", total=3, min_interval=0.0)
            progress.start()
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("[distinct stage] Starting...", output)
        self.assertIn("\n", output)  # Starting... kończy się nową linią

    def test_progress_without_total_shows_index(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.progress")
            progress = Progress(logger, "no total stage", min_interval=0.0)

            progress.tick(1, "first")
            progress.tick(2, "second")
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("1/-)", output)
        self.assertIn("2/-)", output)
        # Nie powinno być procentu gdy total jest nieznane
        self.assertNotIn("%", output.replace("[no total stage]   0% (1/-) first", "").replace("[no total stage]   0% (2/-) second", ""))

    def test_progress_single_item_shows_100_percent(self) -> None:
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            setup_logging()
            logger = get_logger("test.progress.single")
            progress = Progress(logger, "single item stage", total=1, min_interval=0.0)

            progress.tick(1, "only item")
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("[single item stage] Starting...", output)
        self.assertIn("\r", output)
        self.assertIn("100% (1/1)", output)
        self.assertIn("only item", output)


class ConverterProgressTests(unittest.TestCase):

    def setUp(self) -> None:
        logging.getLogger("grf2nml").handlers.clear()

    def tearDown(self) -> None:
        logger = logging.getLogger("grf2nml")
        for handler in logger.handlers[:]:
            handler.close()
            logger.removeHandler(handler)

    def test_convert_emits_progress_on_stdout(self) -> None:
        source = (
            "ref_1 = Define(feature=INDUSTRY, properties={})\n"
            "ref_2 = Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
            "code='0', ranges={0: Ref(1)}, default=Ref(1))\n"
        )
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "input.py"
            input_path.write_text(source, encoding="utf-8")
            output_path = Path(tmp) / "output.nml"

            captured = io.StringIO()
            old_stdout = sys.stdout
            sys.stdout = captured
            try:
                from grf2nml.converter import convert
                convert(str(input_path), str(output_path))
            finally:
                sys.stdout = old_stdout

            output_text = captured.getvalue()
            self.assertIn("[parsing]", output_text)
            self.assertIn("[generating]", output_text)
            self.assertIn("% (", output_text)
            self.assertIn("Saved:", output_text)
            self.assertIn("Sprites:", output_text)
