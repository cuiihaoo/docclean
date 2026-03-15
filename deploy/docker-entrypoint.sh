#!/bin/bash

set -eo pipefail
shopt -s nullglob


case $1 in
  "webserver")
    cd ${PROJECT_HOME}
    echo "Current PATH: $PATH"
    /root/.pyenv/versions/3.11.11/bin/uvicorn  app.async_app:app --host 0.0.0.0 --port 80 --workers 4
    ;;

  "consumer")
    cd ${PROJECT_HOME}
    echo "Starting RocketMQ consumer..."
    /root/.pyenv/versions/3.11.11/bin/python scripts/start_consumer.py
    ;;

  # 无限循环
  "dev")
    echo "进入开发模式，启动ssh"

    /usr/sbin/sshd -D
    while true; do
        sleep 3600  # 等待1小时，可以根据需要调整
    done
    ;;
  "/bin/bash")
    echo "debug mode: starting bash shell"
    ;;
  "bash")
    echo "debug mode: starting bash shell"
    ;;
  *)
    echo "service $1 does not exist"
    echo "usage: $1 <action>"
    exit 1
    ;;

esac

exec "$@"

