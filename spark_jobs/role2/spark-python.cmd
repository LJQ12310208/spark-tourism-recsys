@echo off
setlocal
if not defined JAVA_HOME (echo Set JAVA_HOME to your JDK 8 directory. & exit /b 1)
if not defined SPARK_HOME (echo Set SPARK_HOME to Spark 3.0.3. & exit /b 1)
if not defined PYSPARK_PYTHON (echo Set PYSPARK_PYTHON to your Python 3.9 executable. & exit /b 1)
set "PYSPARK_DRIVER_PYTHON=%PYSPARK_PYTHON%"
set "PYTHONPATH=%SPARK_HOME%\python\lib\pyspark.zip;%SPARK_HOME%\python\lib\py4j-0.10.9-src.zip"
set "PYSPARK_SUBMIT_ARGS=--master local[2] pyspark-shell"
set "SPARK_LOCAL_IP=127.0.0.1"
set "PATH=%JAVA_HOME%\bin;%SPARK_HOME%\bin;%PATH%"
if defined HADOOP_HOME set "PATH=%HADOOP_HOME%\bin;%PATH%"
set "PYTHONDONTWRITEBYTECODE=1"
"%PYSPARK_PYTHON%" %*
exit /b %ERRORLEVEL%
