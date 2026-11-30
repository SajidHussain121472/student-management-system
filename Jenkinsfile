
pipeline {
    agent any

    environment {
        DOCKER_IMAGE = 'sajidturi5/edumanage'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                echo 'EduManage code downloaded successfully!'
            }
        }

        stage('Install Dependencies') {
            steps {
                sh '''
                    python3 -m venv jenkins-venv
                    jenkins-venv/bin/pip install -r requirements.txt
                '''
            }
        }

        stage('Run Automated Tests') {
            steps {
                sh 'jenkins-venv/bin/python -m pytest -v'
            }
        }

        stage('Build Docker Image') {
            steps {
                sh '''
                    docker build -t $DOCKER_IMAGE:latest .
                    docker tag $DOCKER_IMAGE:latest $DOCKER_IMAGE:$GIT_COMMIT
                '''
            }
        }

        stage('Push Docker Image') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'dockerhub-credentials',
                    usernameVariable: 'DOCKERHUB_USERNAME',
                    passwordVariable: 'DOCKERHUB_TOKEN'
                )]) {
                    sh '''
                        echo "$DOCKERHUB_TOKEN" | docker login \
                            -u "$DOCKERHUB_USERNAME" --password-stdin

                        docker push "$DOCKER_IMAGE:latest"
                        docker push "$DOCKER_IMAGE:$GIT_COMMIT"

                        docker logout
                    '''
                }
            }
        }
    }
}
