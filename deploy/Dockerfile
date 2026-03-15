# 该镜像基于 Dockerfile-pre 打包，requirements 有更新或字体文件有更新的时候需要更新该镜像
FROM   docclean-pb-pre:20250808-amd64

# 换源 (使用阿里云 Ubuntu Ports 镜像)
RUN sed -i 's@//.*archive.ubuntu.com@//mirrors.aliyun.com@g' /etc/apt/sources.list && \
    sed -i 's@//ports.ubuntu.com@//mirrors.aliyun.com@g' /etc/apt/sources.list && \
    sed -i 's/security.ubuntu.com/mirrors.aliyun.com/g' /etc/apt/sources.list
# 设置时区
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get clean && apt-get update && apt-get install -y tzdata

RUN ln -snf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime
RUN echo "Asia/Shanghai"  > /etc/timezone

# copy python code
WORKDIR ${PROJECT_HOME}
COPY ./app ${WEBSERVER_HOME}/
COPY ./static ${PROJECT_HOME}/static
COPY ./scripts ${PROJECT_HOME}/scripts
COPY setup_docclean.py ${PROJECT_HOME}/
RUN /root/.pyenv/versions/3.11.11/bin/python setup_docclean.py build_ext --inplace
COPY setup_olmocr.py ${PROJECT_HOME}/
RUN /root/.pyenv/versions/3.11.11/bin/python setup_olmocr.py build_ext --inplace
# 删除源代码，保留 .so 文件
RUN find ./app/doc_cleaner -name "*.py" -type f -delete
RUN find ./app/doc_cleaner -name "*.c" -type f -delete
# 删除pyc
RUN find ./app/doc_cleaner -name "*.pyc" -type f -delete

# docker-entrypoint.sh 已在基础镜像中配置，继承 /k8s/docker-entrypoint.sh
ENV PYENV_ROOT="/root/.pyenv"
ENV PATH="$PYENV_ROOT/shims:$PYENV_ROOT/bin:$PATH"
ENV HTTP_PORT=80
EXPOSE ${HTTP_PORT} 22
