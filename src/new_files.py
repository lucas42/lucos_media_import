#! /usr/local/bin/python3

import os, sys
from datetime import datetime, timedelta
from logic import scan_insert_file
import images
from schedule_tracker import updateScheduleTracker


## Make sure required environment varible is set
if not os.environ.get("MEDIA_DIRECTORY"):
	sys.exit("\033[91mMEDIA_DIRECTORY not set\033[0m")
dirpath = os.environ.get("MEDIA_DIRECTORY")

if not os.path.isdir(dirpath):
	sys.exit("\033[91mMEDIA_DIRECTORY \""+dirpath+"\" is not a directory\033[0m")

# Checks with a file or directory has recently been modified (based on `ctime`)
# Returns boolean
def isRecent(root, file):
	# Ignore hidden files regardless of recency
	if file[0] == ".":
		return False
	path = os.path.join(root, file)
	last_modified = datetime.fromtimestamp(os.path.getctime(path))
	file_age = datetime.now() - last_modified
	return file_age < timedelta(minutes=2)

errorCount = 0

print("["+datetime.now().isoformat()+"] Starting new_files scan of "+dirpath)
recent_files = []
for root, dirs, files in os.walk(dirpath):
	# Build a list of directories which have recently been modified
	# Ensuring os.walk dosen't decend into the other directories
	dirs[:] = [d for d in dirs if isRecent(root, d)]
	for name in files:
		try:
			if isRecent(root, name):
				recent_files.append(os.path.join(root, name))
		except Exception as error:
			print("\033[91m ["+datetime.now().isoformat()+"] "+type(error).__name__ + " " + str(error) + " " + name + "\033[0m", file=sys.stderr)
			errorCount += 1

# Scan the files after building the recent list, so time spent scanning doesn't cause some files to no longer be classed as recent
for file in recent_files:
	try:
		scan_insert_file(file)
	except Exception as error:
		print("\033[91m ["+datetime.now().isoformat()+"] "+type(error).__name__ + " " + str(error) + " " + file + "\033[0m", file=sys.stderr)
		errorCount += 1

message = "New files import encountered "+str(errorCount)+" errors"
if images.sender.given_up:
	message += ", and gave up sending art to lucos_images"
updateScheduleTracker(success=(errorCount == 0 and not images.sender.given_up), message=message, job_name="new_files", frequency=60)
