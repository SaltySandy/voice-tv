@echo off
cd /d "%~dp0.."
echo Running voice pipeline tests... > test-results.txt
python scripts/test_voice_pipeline.py >> test-results.txt 2>&1
echo EXIT_PIPELINE=%ERRORLEVEL%>> test-results.txt
python scripts/test_cnn_rai_flow.py >> test-results.txt 2>&1
echo EXIT_CNN_RAI=%ERRORLEVEL%>> test-results.txt
python scripts/test_team_match_logic.py >> test-results.txt 2>&1
echo EXIT_TEAM=%ERRORLEVEL%>> test-results.txt
type test-results.txt
