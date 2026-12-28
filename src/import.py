#! /usr/local/bin/python3

import os, sys, signal
from logic import scan_insert_file
import images
from loganne import loganneRequest
from schedule_tracker import updateScheduleTracker
from checkpoint import load_checkpoint, save_checkpoint, clear_checkpoint
from datetime import datetime


## Make sure required environment variable is set
if not os.environ.get("MEDIA_DIRECTORY"):
	sys.exit("\033[91mMEDIA_DIRECTORY not set\033[0m")
dirpath = os.environ.get("MEDIA_DIRECTORY")

if not os.path.isdir(dirpath):
	sys.exit("\033[91mMEDIA_DIRECTORY \""+dirpath+"\" is not a directory\033[0m")

## Make sure only running once at a time, using lockfile
try:
	lockfile = open("import.lock", "r")
	pid = lockfile.read()
	lockfile.close()
	if os.path.exists("/proc/"+pid+"/"): # Not fullproof as pids can be reused
		sys.exit("\033[91mImport already running (pid "+pid+")\033[0m")
except FileNotFoundError:
	pass
lockfile = open("import.lock", "w")
lockfile.write(str(os.getpid()))
lockfile.close()

# Load checkpoint — resume from where a previous interrupted run left off
checkpoint = load_checkpoint()
is_resuming = checkpoint["root_files_done"] or len(checkpoint["completed_dirs"]) > 0 or checkpoint["current_dir"] is not None

errorCount = 0

# Install SIGTERM handler: flush checkpoint and post failure to schedule-tracker before exiting.
# This ensures interrupted runs leave an honest alert state rather than going silent.
def handle_sigterm(signum, frame):
	print("["+datetime.now().isoformat()+"] SIGTERM received — flushing checkpoint and exiting", file=sys.stderr)
	save_checkpoint(checkpoint)
	updateScheduleTracker(success=False, message="Import interrupted by SIGTERM after "+str(errorCount)+" errors", job_name="all_files", frequency=(7 * 24 * 60 * 60))
	os.remove("import.lock")
	sys.exit(0)

signal.signal(signal.SIGTERM, handle_sigterm)

# Record in loganne that the script has started
if is_resuming:
	loganneRequest({
		"type": "import",
		"humanReadable": "Resuming interrupted scan of media library",
		"dir": dirpath,
	})
	print("["+datetime.now().isoformat()+"] Resuming interrupted scan of "+dirpath)
else:
	loganneRequest({
		"type": "import",
		"humanReadable": "Scanning for new tracks to include in media library",
		"dir": dirpath,
	})
	print("["+datetime.now().isoformat()+"] Starting scan of "+dirpath)

# Get top-level entries in sorted order (deterministic, so resume skips the right dirs)
top_level_entries = sorted([e for e in os.listdir(dirpath) if not e.startswith('.')])

# Resume the directory an interrupted run was partway through first, regardless of
# where it now falls alphabetically — a new top-level directory appearing between
# runs must not be allowed to clobber its in-progress subdirectory checkpoint (#173).
in_progress_name = checkpoint["current_dir"]["name"] if checkpoint["current_dir"] else None
if in_progress_name in top_level_entries:
	top_level_entries.remove(in_progress_name)
	top_level_entries.insert(0, in_progress_name)

# Step 1: process files directly in the root directory (if not already done)
if not checkpoint["root_files_done"]:
	for name in top_level_entries:
		path = os.path.join(dirpath, name)
		if not os.path.isfile(path):
			continue
		try:
			scan_insert_file(path)
		except Exception as error:
			print("\033[91m ["+datetime.now().isoformat()+"] "+type(error).__name__ + " " + str(error) + " " + path + "\033[0m", file=sys.stderr)
			errorCount += 1
	checkpoint["root_files_done"] = True
	save_checkpoint(checkpoint)

# Step 2: walk each top-level subdirectory. Within a top-level directory, checkpoint
# below top-level granularity — its own loose root files, then each first-level
# subdirectory — so an oversized directory (e.g. `artists`) makes and keeps forward
# progress across interrupted runs instead of restarting from scratch every time it's
# reached. Files added/removed mid-traversal are benign for a "find new files" pass —
# they'll be caught (or ignored) on the following week's traversal. See #173.
for top_dir in top_level_entries:
	top_dir_path = os.path.join(dirpath, top_dir)
	if not os.path.isdir(top_dir_path):
		continue
	if top_dir in checkpoint["completed_dirs"]:
		print("["+datetime.now().isoformat()+"] Skipping already-completed directory: "+top_dir)
		continue

	current = checkpoint["current_dir"]
	if not current or current["name"] != top_dir:
		current = {"name": top_dir, "root_files_done": False, "completed_subdirs": []}
		checkpoint["current_dir"] = current

	print("["+datetime.now().isoformat()+"] Processing directory: "+top_dir)

	# Step 2a: files directly inside this top-level directory (not in any subdirectory) —
	# mirrors the library-root handling above, since a directory can hold a large number
	# of loose files with no subdirectories at all (e.g. `bandcamp`, `songbird`).
	if not current["root_files_done"]:
		for name in sorted(os.listdir(top_dir_path)):
			if name.startswith('.'):
				continue
			path = os.path.join(top_dir_path, name)
			if not os.path.isfile(path):
				continue
			try:
				scan_insert_file(path)
			except Exception as error:
				print("\033[91m ["+datetime.now().isoformat()+"] "+type(error).__name__ + " " + str(error) + " " + path + "\033[0m", file=sys.stderr)
				errorCount += 1
		current["root_files_done"] = True
		save_checkpoint(checkpoint)

	# Step 2b: each first-level subdirectory, walked (and checkpointed) as one unit
	subdirs = sorted(e for e in os.listdir(top_dir_path) if not e.startswith('.') and os.path.isdir(os.path.join(top_dir_path, e)))
	for subdir in subdirs:
		if subdir in current["completed_subdirs"]:
			continue
		for root, dirs, files in os.walk(os.path.join(top_dir_path, subdir)):
			# Ignore hidden files and directories
			files = [f for f in files if not f[0] == '.']
			dirs[:] = [d for d in dirs if not d[0] == '.']
			for name in files:
				try:
					path = os.path.join(root, name)
					scan_insert_file(path)
				except Exception as error:
					print("\033[91m ["+datetime.now().isoformat()+"] "+type(error).__name__ + " " + str(error) + " " + path + "\033[0m", file=sys.stderr)
					errorCount += 1
		current["completed_subdirs"].append(subdir)
		save_checkpoint(checkpoint)

	checkpoint["completed_dirs"].append(top_dir)
	checkpoint["current_dir"] = None
	save_checkpoint(checkpoint)

# Clean completion: clear the checkpoint so the next run starts fresh,
# and post result to schedule-tracker.
clear_checkpoint()
message = "Import encountered "+str(errorCount)+" errors"
if images.sender.given_up:
	message += ", and gave up sending art to lucos_images"
updateScheduleTracker(success=(errorCount == 0 and not images.sender.given_up), message=message, job_name="all_files", frequency=(7 * 24 * 60 * 60))

os.remove("import.lock")
