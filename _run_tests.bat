@echo off
cd /d C:\Users\ihate\Projects\stream-voice-launcher
C:\Python313\python.exe scripts\run_tests.py > _test_run_out.txt 2>&1
echo EXIT:%ERRORLEVEL%>> _test_run_out.txt
