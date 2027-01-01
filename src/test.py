#! /usr/local/bin/python3
import json, os, runpy, shutil, tempfile, traceback, unittest
from unittest.mock import patch, MagicMock

# Set the media prefix to a known value for testing
os.environ["MEDIA_PREFIX"] = "http://example.org/media_library/"

# Set MEDIA_API and KEY_LUCOS_MEDIA_METADATA_API to broken values to avoid errors for not having it set
# (Shouldn't actually be called within logic tests)
os.environ["MEDIA_API"] = "http://localhost:000/null"
os.environ["KEY_LUCOS_MEDIA_METADATA_API"] = "invalidkey"

# Set SYSTEM and SCHEDULE_TRACKER_ENDPOINT to broken values so schedule_tracker imports cleanly
# (Shouldn't actually be called — updateScheduleTracker is mocked in tests that exercise it)
os.environ["SYSTEM"] = "lucos_media_import"
os.environ["SCHEDULE_TRACKER_ENDPOINT"] = "http://localhost:000/v2/report-status"

# Set LOGANNE_ENDPOINT and its key to broken values so loganne imports cleanly
# (Shouldn't actually be called — loganne is mocked in tests that exercise it)
os.environ["LOGANNE_ENDPOINT"] = "http://localhost:000/events"
os.environ["KEY_LUCOS_LOGANNE"] = "invalidkey"

# Settings for images (every request is mocked in its tests)
os.environ["IMAGES_ORIGIN"] = "http://images.example.org"
os.environ["KEY_LUCOS_IMAGES"] = "invalidkey"
os.environ["ENVIRONMENT"] = "testing"

# Units under test
from logic import scan_file, scan_insert_file
import image_api, media_api

# Most tests aren't about art, so never send any to lucos_images
no_art_sent = patch('image_api.session.put', side_effect=AssertionError("Unexpected request to lucos_images"))

testcases = [
	{
		'comment': "Normal Track",
		'path': "test_tracks/A Testing Day.mp3",
		'expected_data': {
			'duration': 4,
			'tags': {
				'title': [{'name': 'A Testing Day'}],
				'artist': [{'name': 'Computerface'}],
			},
			'url': "http://example.org/media_library/test_tracks/A Testing Day.mp3",
			'fingerprint': 'AQAAEA8lJhmDMwyeZRmMH_mHZDmD5j1-XKGJ_MbUEezx43gIwIghQgAhmIBCSEKpBA',
		}
	},
	{
		'comment': "Short Track is skipped",
		'path': "test_tracks/Short.mp3",
		'expected_error': "Empty Track",
	},
	{
		'comment': "Empty Track is skipped",
		'path': "test_tracks/Empty.mp3",
		'expected_error': "Empty Track",
	},
	{
		'comment': "Track without title defaults to filename",
		'path': "test_tracks/No Title.mp3",
		'expected_data': {
			'duration': 4,
			'tags': {
				'title': [{'name': 'No Title'}],
				'artist': [{'name': 'Computerface'}],
			},
			'url': "http://example.org/media_library/test_tracks/No Title.mp3",
			'fingerprint': 'AQAAD1dCbZqQa4RLpXj0QHnwH2nFI4-SHTzuHOeK_vAaHS2PE4GMMQogp4QFgAlDEAM',
		}
	},
	{
		'comment': "An artists of 'Various' is ignored",
		'path': "test_tracks/Various Artists.mp3",
		'expected_data': {
			'duration': 3,
			'tags': {
				'title': [{'name': 'Testing Artists'}],
				'album': [{'name': 'Compilations'}],
			},
			'url': "http://example.org/media_library/test_tracks/Various Artists.mp3",
			'fingerprint': 'AQAABtm2i1GChOrx4cmH8QO5MwAAARVGAA',
		}
	},
	{
		'comment': "A non-audio file returns None",
		'path': "test_tracks/lockdown-compositions.jpg",
		'expected_data': None,
	},
	{
		'comment': "Tracks in directory of known provenance set provenance tag",
		'path': "test_tracks/ceol srl/bandcamp/A Testing Band.mp3",
		'expected_data': {
			'duration': 4,
			'tags': {
				'title': [{'name': 'A Testing Band'}],
				'artist': [{'name': 'The Very Camp Band'}],
				'provenance': [{'name': 'bandcamp'}],
			},
			'url': "http://example.org/media_library/test_tracks/ceol srl/bandcamp/A Testing Band.mp3",
			'fingerprint': 'AQAAEpU0R1tQNUcfNMezIHwbNM9xDX-hKuvxXkmC6YIfFEePo9cBIwARQiAIDAEWYREJAQ',
		}
	},
	{
		'comment': "A track longer than 60 seconds",
		'path': "test_tracks/An Extended Testing Day.mp3",
		'expected_data': {
			'duration': 63,
			'tags': {
				'title': [{'name': 'An Extended Testing Day'}],
			},
			'url': "http://example.org/media_library/test_tracks/An Extended Testing Day.mp3",
			'fingerprint': 'AQABz6-UKWPwMhPOcIHx4y2aTw_CPNAvIk_GJnjhM8HxkHgWPoFH48kFPw4uMtPxLNkC4w-eHMmzI4-Cdmj245KDB_lNPHbgWReFZxmRH36MR0nGBFcHH7GO5EmEWtJRRzc-7Exz_GCyTEqOUA9PJA3V43jgK3hesAr2ZUc-J3jhH2cOrY_hHTmL5sd7HF9UmFNyJKeR33CeDW8enMwI40c_HblyQ3tF5DyePEZ_NKeOv8LHDg3HxCr6oNeP5smGi3nwTMpg_PihL8O1o-FR_sEj4yfyE62PMNe2FA96NHW241GSR-iZEc0R60iWR0LTJDnxC_-xpwGbEx6VREfSjDxiRsOD5jnKE0_Ah8GuREf8OUHzotJJaM-Q8sZf-ES_F8eJhzJSNjOSJ0cTX-g3vFmWDM1IFD98TUfCJzty4snY4G_QPPFRGTfOMCLh5cXhH9dmXFmWJUczC11v_EiePciXDxe8HM_xHPkL3Y8gLr6RJ5uOH76Ef1PwKAmXoPmLSjd0Db6SwFZPHGeD-WkIhqkSNFeCxDxyBoefH88DVsGVLNgf_CHC7Kh8QisXI93xw8_R4zbxLDLKTEKyzBnyw7mHM4vwlJPgHz96IcwVJHyo4x-ejGlwHX6CH89WlBkTfWhGPDl8ChcnJsbDKIP_4w-FP0Py0ciTHUWz-HgiZ_gZ5MfTOEhnZTOemcVPuKaGM2UyXMoy-CmuQ8sj4dLRNKqOY2caPC-oOQpOSYOaRcV7_Icf4gcf7Mti_An6IsyPM4fWx0j34jyaD8eJh3KQspmF5Ppw5zr8bHhYZnhG-PiP5hPSJ9mR7MSTPfjToHl-9LhvPBw5mD8e9DqaJ5txZWVQMhHRPPiFPI-RnIlynIf5408aPMfPIP_Q0I_RaxPyHD2LRvsW4UoYBn1GovmRVC7CXBGaRj3xY3-OpwHTDs0XIWkWpYgpCg-aH-Xx5AefSMGePcjDCs1R8kTLHfqP9PCP_riJb8YzKUc6Z1CdI_3xKcHDcIF_HLeG5ksuhHl4JM7xjE3ww5fxB_9W4hkTwTuewz_-LAmeJcrg8fiNB8mzI4-Cw4uPy8FP_MjTOIJnccaz9Mhv-McXL8GlLIN_XIeuCL2So1ePY2dzPG_AZNSC8MmQNNRxl3jg8QqeF9mDj4LCH-F-NCN6xToupMiPl4OPfDiax5iP5qjMDM2PPsc7tD-Os02MD_5w9MFrHE3EJNlCAAAAAAAAAAAAAAAAAAAAAAAgCDEQCAEMsABoAhg0gBBBQQCGAcAYAAQwJZFA5DAHsBHEESGYZZAwASBkghCAGYJOsEcYI0YIQowByhBBBGAOCMCcEAIYIIiwBApGKABOMAcAYGIIIcghCglGjCOCUAAgEUIQYoQgThCDSUPOMEEMAIJpQQgCmlBHhASEgQAMI4xK4AxgAAhFmKQICMAMA4IzAQTjgBDCkGFAGIMdQY4wxqBhAihiGBCIMAECApgJphAgQAFBiRNKAcYEoIQxJQgGhiBlvCEMMOMAooYBIYlhghDgnBOYNOQAAUgwTowggElBiEAAOAAYEUwIA7CAggFFnCAEOCGYA0AoaAERTAGBjCGEAioAJIIAIxwzABBDlVMGOwIgMFYAhgkAgikCCmIMAAIeNAAYgoUFwTAGoAPCCkaUQUAQYIFhwgHBDSHCCMAEYQAJgwABkngitECAYCAQE8ARJ6xyDA',
		}
	},
]
failures = 0

for case in testcases:
	try:
		actual_data = scan_file(case["path"])
		if "expected_error" in case:
			print("\033[91mFailed\033[0m \"" + case['comment'] + "\".  No error raised.")
			print(actual_data["duration"])
			failures += 1
			continue
		if case["expected_data"] != actual_data:
			print("\033[91mFailed\033[0m \"" + case['comment'] + "\".  Returned \033[91m" + str(actual_data) + "\033[0m, expected " + str(case['expected_data']))
			failures += 1
	except Exception as error:
		if "expected_error" not in case:
			print("\033[91mFailed\033[0m \"" + case['comment'] + "\".  Unexpected error raised: \033[91m"+type(error).__name__ + " " + str(error) + "\033[0m")
			traceback.print_exception(error)
			failures += 1
		elif case["expected_error"] != str(error):
			print("\033[91mFailed\033[0m \"" + case['comment'] + "\".  Mismatched error message: Returned \033[91m" + str(error) + "\033[0m, expected " + str(case['expected_error']))
			traceback.print_exception(error)
			failures += 1

if (failures > 0):
	print("\033[91m"+str(failures) + " failures\033[0m in " + str(len(testcases)) + " cases.")
	exit(1)
else:
	print("All " + str(len(testcases)) + " cases passed.")


class TestScanInsertFileAlbum(unittest.TestCase):
	"""Tests for album tag handling in scan_insert_file."""

	@patch('logic.insertTrack')
	def test_album_tag_sent_as_bare_name(self, mock_insert):
		"""When track has an album tag, it is sent as a bare name (no URI) to insertTrack."""
		scan_insert_file("test_tracks/Various Artists.mp3")
		mock_insert.assert_called_once()
		trackdata = mock_insert.call_args[0][0]
		self.assertEqual(trackdata["tags"]["album"], [{"name": "Compilations"}])

	@patch('logic.insertTrack')
	def test_no_album_tag_passes_through(self, mock_insert):
		"""When track has no album tag, insertTrack is still called and album is absent."""
		scan_insert_file("test_tracks/A Testing Day.mp3")
		mock_insert.assert_called_once()
		trackdata = mock_insert.call_args[0][0]
		self.assertNotIn("album", trackdata["tags"])

	@patch('logic.insertTrack')
	def test_non_audio_file_skips_insert(self, mock_insert):
		"""Non-audio files result in insertTrack not being called."""
		scan_insert_file("test_tracks/lockdown-compositions.jpg")
		mock_insert.assert_not_called()


class TestNewFilesContinuesAfterScanError(unittest.TestCase):
	"""Tests that the new_files.py scan loop keeps processing after one file fails (#186)."""

	def setUp(self):
		self.tmpdir = tempfile.TemporaryDirectory()
		# Fresh copies so ctime is "now" and both files pass new_files.py's 2-minute recency check.
		shutil.copy("test_tracks/Empty.mp3", os.path.join(self.tmpdir.name, "Empty.mp3"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(self.tmpdir.name, "A Testing Day.mp3"))

	def tearDown(self):
		self.tmpdir.cleanup()

	@patch('schedule_tracker.updateScheduleTracker')
	@patch('logic.insertTrack')
	def test_good_file_imported_despite_earlier_scan_error(self, mock_insert, mock_tracker):
		"""A file that raises during scan_insert_file (Empty.mp3) doesn't stop a later file being imported."""
		with patch.dict(os.environ, {"MEDIA_DIRECTORY": self.tmpdir.name}):
			runpy.run_path("new_files.py", run_name="new_files_under_test")
		mock_insert.assert_called_once()
		trackdata = mock_insert.call_args[0][0]
		self.assertEqual(trackdata["tags"]["title"], [{"name": "A Testing Day"}])

	@patch('schedule_tracker.updateScheduleTracker')
	@patch('logic.insertTrack')
	def test_scan_error_reported_as_failure(self, mock_insert, mock_tracker):
		"""A scan error is counted and reported to schedule-tracker as a failure, not silently swallowed."""
		with patch.dict(os.environ, {"MEDIA_DIRECTORY": self.tmpdir.name}):
			runpy.run_path("new_files.py", run_name="new_files_under_test")
		mock_tracker.assert_called_once()
		self.assertEqual(mock_tracker.call_args.kwargs["success"], False)


from checkpoint import load_checkpoint, save_checkpoint, clear_checkpoint


class TestCheckpoint(unittest.TestCase):
	"""Tests for the on-disk checkpoint module used by the resumable import scan."""

	def setUp(self):
		self.tmpdir = tempfile.TemporaryDirectory()
		self.env_patch = patch.dict(os.environ, {"STATE_DIR": self.tmpdir.name})
		self.env_patch.start()

	def tearDown(self):
		self.env_patch.stop()
		self.tmpdir.cleanup()

	def _checkpoint_path(self):
		return os.path.join(self.tmpdir.name, "import_checkpoint.json")

	def test_load_returns_empty_when_no_file(self):
		"""load_checkpoint returns a fresh empty checkpoint when no file exists."""
		result = load_checkpoint()
		self.assertEqual(result, {"root_files_done": False, "completed_dirs": [], "current_dir": None})

	def test_save_and_load_roundtrip(self):
		"""save_checkpoint persists data that load_checkpoint can recover."""
		checkpoint = {
			"root_files_done": True,
			"completed_dirs": ["Albums", "Singles"],
			"current_dir": {"name": "Compilations", "root_files_done": True, "completed_subdirs": ["A"]},
		}
		save_checkpoint(checkpoint)
		loaded = load_checkpoint()
		self.assertEqual(loaded, checkpoint)

	def test_load_defaults_current_dir_for_pre_173_checkpoint(self):
		"""A checkpoint written before #173 (no current_dir key) loads cleanly, defaulting current_dir to None."""
		filepath = self._checkpoint_path()
		os.makedirs(os.path.dirname(filepath), exist_ok=True)
		with open(filepath, "w") as f:
			json.dump({"root_files_done": True, "completed_dirs": ["Xmas"]}, f)
		result = load_checkpoint()
		self.assertEqual(result, {"root_files_done": True, "completed_dirs": ["Xmas"], "current_dir": None})

	def test_save_creates_state_dir_if_missing(self):
		"""save_checkpoint creates the state directory if it doesn't exist yet."""
		nested_dir = os.path.join(self.tmpdir.name, "nested", "state")
		with patch.dict(os.environ, {"STATE_DIR": nested_dir}):
			checkpoint = {"root_files_done": False, "completed_dirs": []}
			save_checkpoint(checkpoint)
			self.assertTrue(os.path.isfile(os.path.join(nested_dir, "import_checkpoint.json")))

	def test_clear_removes_checkpoint_file(self):
		"""clear_checkpoint removes the checkpoint file."""
		save_checkpoint({"root_files_done": True, "completed_dirs": []})
		self.assertTrue(os.path.isfile(self._checkpoint_path()))
		clear_checkpoint()
		self.assertFalse(os.path.isfile(self._checkpoint_path()))

	def test_clear_does_not_raise_when_no_file(self):
		"""clear_checkpoint is safe to call when no checkpoint file exists."""
		clear_checkpoint()  # should not raise

	def test_load_after_clear_returns_empty(self):
		"""After clear_checkpoint, load_checkpoint returns a fresh empty checkpoint."""
		save_checkpoint({"root_files_done": True, "completed_dirs": ["Albums"]})
		clear_checkpoint()
		result = load_checkpoint()
		self.assertEqual(result, {"root_files_done": False, "completed_dirs": [], "current_dir": None})

	def test_load_returns_empty_on_corrupt_file(self):
		"""load_checkpoint returns a fresh empty checkpoint when the file is corrupt (e.g. truncated by a mid-write SIGKILL)."""
		filepath = self._checkpoint_path()
		with open(filepath, "w") as f:
			f.write("")  # zero-byte / invalid JSON
		result = load_checkpoint()
		self.assertEqual(result, {"root_files_done": False, "completed_dirs": [], "current_dir": None})


class TestImportCheckpointsWithinTopLevelDir(unittest.TestCase):
	"""Tests for below-top-level-directory checkpointing in import.py (#173): a top-level
	directory's own loose root files and each first-level subdirectory are checkpointed
	independently, so an oversized directory (e.g. `artists`) makes and keeps forward
	progress across interrupted runs instead of restarting from scratch every time."""

	def setUp(self):
		self.tmpdir = tempfile.TemporaryDirectory()
		self.media_dir = os.path.join(self.tmpdir.name, "media")
		self.state_dir = os.path.join(self.tmpdir.name, "state")
		os.makedirs(self.media_dir)
		os.makedirs(self.state_dir)
		self.env_patch = patch.dict(os.environ, {"MEDIA_DIRECTORY": self.media_dir, "STATE_DIR": self.state_dir})
		self.env_patch.start()

	def tearDown(self):
		self.env_patch.stop()
		self.tmpdir.cleanup()
		lockfile = os.path.join(os.getcwd(), "import.lock")
		if os.path.exists(lockfile):
			os.remove(lockfile)

	def _checkpoint_path(self):
		return os.path.join(self.state_dir, "import_checkpoint.json")

	@patch('schedule_tracker.updateScheduleTracker')
	@patch('loganne.session.post')
	@patch('logic.insertTrack')
	def test_loganne_events(self, mock_insert, mock_post, mock_tracker):
		"""Checks the whole body of each event sent, as other systems read them."""
		for human_readable, checkpoint in [
			("Scanning for new tracks to include in media library", None),
			("Resuming interrupted scan of media library", {"root_files_done": True, "completed_dirs": [], "current_dir": None}),
		]:
			if checkpoint:
				with open(self._checkpoint_path(), "w") as f:
					json.dump(checkpoint, f)
			mock_post.reset_mock()
			runpy.run_path("import.py", run_name="import_under_test")
			mock_post.assert_called_once()
			self.assertEqual(mock_post.call_args.kwargs["json"], {
				"type": "import",
				"source": "lucos_media_import",
				"humanReadable": human_readable,
				"level": "routine",
				"dir": self.media_dir,
			})

	def test_startup_refused_without_loganne_variables(self):
		for name in ["SYSTEM", "LOGANNE_ENDPOINT", "KEY_LUCOS_LOGANNE"]:
			for value in ["", " "]:
				result = subprocess.run(["sh", "startup.sh"], env={**os.environ, name: value}, capture_output=True, text=True, timeout=10)
				self.assertEqual(result.returncode, 1)
				self.assertEqual(result.stderr, name+" environment variable not set\n")

	@patch('schedule_tracker.updateScheduleTracker')
	@patch('loganne.updateLoganne')
	@patch('logic.insertTrack')
	def test_loose_root_files_and_subdirs_all_scanned_and_checkpoint_cleared(self, mock_insert, mock_loganne, mock_tracker):
		"""A top-level dir's own loose root file and its subdirectories are all scanned in one run, which then clears the checkpoint."""
		artists = os.path.join(self.media_dir, "artists")
		os.makedirs(os.path.join(artists, "Slade"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(artists, "root-track.mp3"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(artists, "Slade", "track.mp3"))

		runpy.run_path("import.py", run_name="import_under_test")

		scanned_urls = [call.args[0]["url"] for call in mock_insert.call_args_list]
		self.assertEqual(len(scanned_urls), 2)
		self.assertTrue(any("root-track.mp3" in u for u in scanned_urls))
		self.assertTrue(any("Slade" in u for u in scanned_urls))
		self.assertFalse(os.path.exists(self._checkpoint_path()), "clean completion clears the checkpoint")
		mock_tracker.assert_called_with(success=True, message=unittest.mock.ANY, job_name="all_files", frequency=7 * 24 * 60 * 60)

	@patch('schedule_tracker.updateScheduleTracker')
	@patch('loganne.updateLoganne')
	@patch('logic.insertTrack')
	def test_resume_skips_completed_subdir_but_scans_the_remaining_one(self, mock_insert, mock_loganne, mock_tracker):
		"""A checkpoint left mid-way through a top-level dir's subdirectories is honoured on resume — the completed subdir isn't rescanned."""
		artists = os.path.join(self.media_dir, "artists")
		os.makedirs(os.path.join(artists, "Slade"))
		os.makedirs(os.path.join(artists, "Yes"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(artists, "root-track.mp3"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(artists, "Slade", "track.mp3"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(artists, "Yes", "track.mp3"))

		with open(self._checkpoint_path(), "w") as f:
			json.dump({
				"root_files_done": True,
				"completed_dirs": [],
				"current_dir": {"name": "artists", "root_files_done": True, "completed_subdirs": ["Slade"]},
			}, f)

		runpy.run_path("import.py", run_name="import_under_test")

		scanned_urls = [call.args[0]["url"] for call in mock_insert.call_args_list]
		self.assertEqual(len(scanned_urls), 1, "only the not-yet-completed subdir should be scanned")
		self.assertTrue("Yes" in scanned_urls[0])
		self.assertFalse(os.path.exists(self._checkpoint_path()), "reaching the end of the scan clears the checkpoint")

	@patch('schedule_tracker.updateScheduleTracker')
	@patch('loganne.updateLoganne')
	@patch('logic.insertTrack')
	def test_new_earlier_sorting_dir_does_not_clobber_in_progress_dir_checkpoint(self, mock_insert, mock_loganne, mock_tracker):
		"""A new top-level directory that sorts before the in-progress one (e.g. `ambient` before `artists`) must not
		overwrite current_dir and discard the in-progress directory's completed_subdirs (regression for review feedback
		on #188 — the fix processes the checkpointed in-progress directory first regardless of alphabetical order)."""
		artists = os.path.join(self.media_dir, "artists")
		os.makedirs(os.path.join(artists, "Slade"))
		os.makedirs(os.path.join(artists, "Yes"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(artists, "root-track.mp3"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(artists, "Slade", "track.mp3"))
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(artists, "Yes", "track.mp3"))

		# A brand new top-level directory added to the library since the interrupted run — sorts before "artists".
		ambient = os.path.join(self.media_dir, "ambient")
		os.makedirs(ambient)
		shutil.copy("test_tracks/A Testing Day.mp3", os.path.join(ambient, "track.mp3"))

		with open(self._checkpoint_path(), "w") as f:
			json.dump({
				"root_files_done": True,
				"completed_dirs": [],
				"current_dir": {"name": "artists", "root_files_done": True, "completed_subdirs": ["Slade"]},
			}, f)

		runpy.run_path("import.py", run_name="import_under_test")

		scanned_urls = [call.args[0]["url"] for call in mock_insert.call_args_list]
		self.assertEqual(len(scanned_urls), 2, "the already-completed Slade subdir must not be rescanned")
		self.assertTrue(any("ambient" in u for u in scanned_urls), "the new directory should still be scanned")
		self.assertTrue(any("Yes" in u for u in scanned_urls), "the remaining subdir of the in-progress directory should be scanned")
		self.assertFalse(os.path.exists(self._checkpoint_path()), "reaching the end of the scan clears the checkpoint")


import hashlib, subprocess, requests, taglib

ART_PATH = "test_tracks/lockdown-compositions.jpg"
with open(ART_PATH, "rb") as art_file:
	ART = art_file.read()
ART_URL = "http://images.example.org/images/"+hashlib.sha256(ART).hexdigest()

def images_response(status, body=None):
	response = MagicMock(status_code=status, text="")
	if status >= 400:
		response.raise_for_status.side_effect = requests.HTTPError("Status "+str(status))
	response.json.return_value = body
	return response

def fake_images(url, **kwargs):
	return images_response(201, {"url": url})

class ArtTestCase(unittest.TestCase):
	def setUp(self):
		self.tmpdir = tempfile.TemporaryDirectory()
		image_api.failures_in_a_row = 0

	def tearDown(self):
		image_api.failures_in_a_row = 0
		self.tmpdir.cleanup()

	def track(self, extension, art=True):
		"""A copy of a test track in the given format, with the art embedded."""
		path = os.path.join(self.tmpdir.name, ("art." if art else "plain.")+extension)
		command = ["ffmpeg", "-loglevel", "error", "-y", "-i", "test_tracks/A Testing Day.mp3"]
		# ffmpeg can't put art in Ogg, so TagLib does that below
		if art and extension != "ogg":
			command += ["-i", ART_PATH, "-map", "0:a", "-map", "1", "-c:v", "copy", "-disposition:v", "attached_pic"]
		else:
			command += ["-map", "0:a"]
		subprocess.run(command+[path], check=True)
		if art and extension == "ogg":
			self.set_pictures(path, [taglib.Picture(data=ART, mime_type="image/jpeg")])
		return path

	def set_pictures(self, path, pictures):
		with taglib.File(path) as audio_file:
			audio_file.pictures = pictures
			audio_file.save()

	def scan(self, path, put=fake_images):
		with patch('image_api.session.put', side_effect=put) as mock_put, patch('logic.insertTrack') as mock_insert:
			scan_insert_file(path)
		mock_insert.assert_called_once()
		return mock_insert.call_args[0][0]["tags"], mock_put

class TestEmbeddedArt(ArtTestCase):
	def test_art_is_sent_and_set_as_img_for_each_format(self):
		for extension in ["mp3", "ogg", "flac", "m4a"]:
			with self.subTest(extension):
				tags, put = self.scan(self.track(extension))
				self.assertEqual(tags["img"], [{"name": ART_URL}])
				self.assertEqual(put.call_args.kwargs["files"], {"file": ART})
				self.assertEqual(put.call_args.kwargs["data"]["provenance"], "ambiguous")

	def test_provenance_comes_from_the_folder(self):
		folder = os.path.join(self.tmpdir.name, "ceol srl", "bandcamp")
		os.makedirs(folder)
		path = shutil.copy(self.track("mp3"), folder)
		_, put = self.scan(path)
		self.assertEqual(put.call_args.kwargs["data"]["provenance"], "bandcamp")
		self.assertTrue(put.call_args.kwargs["data"]["source_uri"].endswith("/ceol srl/bandcamp/art.mp3"))

	def test_front_cover_is_preferred_to_the_first_picture(self):
		path = self.track("flac", art=False)
		back = taglib.Picture(data=b"back", mime_type="image/jpeg", picture_type="Back Cover")
		front = taglib.Picture(data=b"front", mime_type="image/jpeg", picture_type="Front Cover")
		self.set_pictures(path, [back, front])
		self.assertEqual(self.scan(path)[1].call_args.kwargs["files"], {"file": b"front"})
		self.set_pictures(path, [back])
		self.assertEqual(self.scan(path)[1].call_args.kwargs["files"], {"file": b"back"})

	def test_img_is_only_set_where_missing(self):
		# The API's `If-None-Match: *` is what stops an existing img being replaced
		path = self.track("mp3")
		with patch('image_api.session.put', side_effect=fake_images), patch('media_api.session.put') as api_put:
			scan_insert_file(path)
		self.assertEqual(api_put.call_args.kwargs["headers"]["If-None-Match"], "*")
		self.assertEqual(json.loads(api_put.call_args.kwargs["data"])["tags"]["img"], [{"name": ART_URL}])

	def test_a_second_scan_sends_the_same_request(self):
		path = self.track("mp3")
		self.assertEqual(self.scan(path)[0], self.scan(path)[0])

	def test_file_without_art_has_no_img_and_sends_nothing(self):
		tags, put = self.scan(self.track("mp3", art=False))
		self.assertNotIn("img", tags)
		put.assert_not_called()

	def test_refused_image_is_not_counted_against_lucos_images(self):
		path = self.track("mp3")
		for _ in range(image_api.FAILURE_LIMIT + 1):
			tags, put = self.scan(path, put=lambda *a, **k: images_response(415))
			self.assertNotIn("img", tags)
			put.assert_called_once()
		self.assertFalse(image_api.given_up())

	def test_gives_up_after_five_failures_in_a_row(self):
		path = self.track("mp3")
		for failure in [requests.ConnectionError(), images_response(500), images_response(401), images_response(403)]:
			with self.subTest(failure):
				image_api.failures_in_a_row = 0
				def put(*args, **kwargs):
					if isinstance(failure, Exception):
						raise failure
					return failure
				for attempt in range(image_api.FAILURE_LIMIT):
					self.assertFalse(image_api.given_up())
					tags, _ = self.scan(path, put=put)
					self.assertNotIn("img", tags)
				self.assertTrue(image_api.given_up())
				_, mock_put = self.scan(path, put=put)
				mock_put.assert_not_called()

	def test_a_success_resets_the_count(self):
		path = self.track("mp3")
		for _ in range(2):
			for _ in range(image_api.FAILURE_LIMIT - 1):
				self.scan(path, put=lambda *a, **k: images_response(500))
			self.scan(path)
		self.assertFalse(image_api.given_up())

	@patch('schedule_tracker.updateScheduleTracker')
	def test_giving_up_is_reported_as_a_failure(self, mock_tracker):
		image_api.failures_in_a_row = image_api.FAILURE_LIMIT
		with patch.dict(os.environ, {"MEDIA_DIRECTORY": self.tmpdir.name}):
			runpy.run_path("new_files.py", run_name="new_files_under_test")
		self.assertFalse(mock_tracker.call_args.kwargs["success"])

from logic import choose_cover, scan_folder

def album_response(status, body=None, action="albumUpdated"):
	response = images_response(status, body)
	response.headers = {"Album-Action": action}
	return response

class TestChooseCover(unittest.TestCase):
	def test_choice(self):
		for names, expected in [
			([], None),
			(["track.mp3", "notes.txt"], None),
			(["scan.JPG", "track.mp3"], "scan.JPG"),
			(["back.jpg"], "back.jpg"),
			(["a.jpg", "b.jpg"], None),
			(["a.jpg", "Folder.jpg"], "Folder.jpg"),
			(["front.png", "Cover 2.jpeg", "a.jpg"], "Cover 2.jpeg"),
			(["cover back.jpg", "front-cd.jpg", "cover_inside.jpg", "inlay front.jpg", "rear cover.jpg"], None),
			(["discovery.jpg", "b.jpg"], None),
		]:
			with self.subTest(names):
				self.assertEqual(choose_cover(names), expected)

class TestFolderCover(ArtTestCase):
	def setUp(self):
		super().setUp()
		for name in ["A Testing Day.mp3", "No Title.mp3"]:
			shutil.copy("test_tracks/"+name, self.tmpdir.name)
		shutil.copy(ART_PATH, os.path.join(self.tmpdir.name, "cover.jpg"))

	def scan_folder(self, api=None, put=fake_images):
		with patch('image_api.session.put', side_effect=put) as images_put, patch('logic.insertTrack'), patch('media_api.session.put') as api_put:
			api_put.side_effect = [api or album_response(200)]
			errors = scan_folder(self.tmpdir.name, sorted(os.listdir(self.tmpdir.name)))
		return errors, images_put, api_put

	def test_cover_is_sent_with_every_fingerprint(self):
		errors, images_put, api_put = self.scan_folder()
		self.assertEqual(errors, 0)
		images_put.assert_called_once()
		self.assertTrue(images_put.call_args.kwargs["data"]["source_uri"].endswith("/cover.jpg"))
		self.assertEqual(api_put.call_args.args[0], "http://localhost:000/null/v3/albums/image")
		self.assertEqual(api_put.call_args.kwargs["headers"]["If-None-Match"], "*")
		body = api_put.call_args.kwargs["json"]
		self.assertEqual(body["image"], ART_URL)
		self.assertEqual(len(body["trackFingerprints"]), 2)

	def test_files_which_cant_be_scanned_are_left_out(self):
		shutil.copy("test_tracks/Empty.mp3", self.tmpdir.name)
		errors, _, api_put = self.scan_folder()
		self.assertEqual(errors, 1)
		self.assertEqual(len(api_put.call_args.kwargs["json"]["trackFingerprints"]), 2)

	def test_nothing_sent_if_no_file_can_be_scanned(self):
		os.remove(os.path.join(self.tmpdir.name, "A Testing Day.mp3"))
		os.remove(os.path.join(self.tmpdir.name, "No Title.mp3"))
		shutil.copy("test_tracks/Empty.mp3", self.tmpdir.name)
		errors, images_put, api_put = self.scan_folder()
		self.assertEqual(errors, 1)
		images_put.assert_not_called()
		api_put.assert_not_called()

	def test_nothing_sent_to_api_if_lucos_images_fails(self):
		for failure in [images_response(415), images_response(401), images_response(500)]:
			errors, _, api_put = self.scan_folder(put=lambda *a, **k: failure)
			self.assertEqual(errors, 0)
			api_put.assert_not_called()
		self.assertEqual(image_api.failures_in_a_row, 2)

	def test_no_matching_album_is_not_an_error(self):
		errors, _, _ = self.scan_folder(api=album_response(404, {"code": "no_match"}))
		self.assertEqual(errors, 0)

	def test_other_api_errors_are_counted(self):
		for failure in [album_response(400, {"code": "bad_request"}), album_response(404, {}), album_response(302), requests.ConnectionError()]:
			with self.subTest(failure):
				errors, _, _ = self.scan_folder(api=failure)
				self.assertEqual(errors, 1)

class TestImageApiSession(unittest.TestCase):
	def test_retries_like_the_media_api(self):
		retries = image_api.session.get_adapter(image_api.apiurl+"/images/x").max_retries
		media_retries = media_api.session.get_adapter(media_api.apiurl+"/v3/tracks").max_retries
		self.assertEqual((retries.total, retries.status_forcelist), (media_retries.total, media_retries.status_forcelist))

class TestNewFilesFolders(ArtTestCase):
	def run_new_files(self, old=()):
		"""Runs new_files.py over a folder holding a track and a cover, with the named files made to look old."""
		shutil.copy("test_tracks/A Testing Day.mp3", self.tmpdir.name)
		shutil.copy(ART_PATH, os.path.join(self.tmpdir.name, "cover.jpg"))
		open(os.path.join(self.tmpdir.name, ".hidden"), "w").close()
		getctime = os.path.getctime
		old = set(old) | {".hidden"}
		with patch('os.path.getctime', side_effect=lambda path: 0 if os.path.basename(path) in old else getctime(path)), \
				patch.dict(os.environ, {"MEDIA_DIRECTORY": self.tmpdir.name}), \
				patch('image_api.session.put', side_effect=fake_images), \
				patch('logic.insertTrack') as mock_insert, patch('media_api.session.put') as api_put, \
				patch('schedule_tracker.updateScheduleTracker') as mock_tracker:
			api_put.return_value = album_response(200)
			runpy.run_path("new_files.py", run_name="new_files_under_test")
		self.assertTrue(mock_tracker.call_args.kwargs["success"])
		return mock_insert, api_put

	def test_an_entirely_new_folder_gets_its_cover(self):
		mock_insert, api_put = self.run_new_files()
		mock_insert.assert_called_once()
		self.assertTrue(api_put.call_args.args[0].endswith("/v3/albums/image"))

	def test_only_recent_files_are_scanned_in_an_existing_folder(self):
		mock_insert, api_put = self.run_new_files(old=["cover.jpg"])
		mock_insert.assert_called_once()
		api_put.assert_not_called()

	def test_a_folder_with_nothing_recent_is_ignored(self):
		mock_insert, api_put = self.run_new_files(old=["cover.jpg", "A Testing Day.mp3"])
		mock_insert.assert_not_called()
		api_put.assert_not_called()

if __name__ == '__main__':
	no_art_sent.start()
	unittest.main()
