@echo off
rem ct - run a script of the Claude memory with the Python that belongs to it.
rem   ct recall.py --situation "..."
rem A bare python may be another one, without the packages: then recall quietly gets worse. So never use it; use ct.
rem Twin for sh: the file ct, beside this one. This file needs CRLF line ends and plain ASCII.
setlocal
if not defined CLAUDETYL_HOME set "CLAUDETYL_HOME=%~dp0."
if not exist "%CLAUDETYL_HOME%\workspace\venv\Scripts\python.exe" goto missing
"%CLAUDETYL_HOME%\workspace\venv\Scripts\python.exe" "%CLAUDETYL_HOME%\workspace\ct_run.py" %*
exit /b %ERRORLEVEL%
:missing
echo ct: there is no Python under "%CLAUDETYL_HOME%\workspace\venv"; run the setup again 1>&2
exit /b 127
