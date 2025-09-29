import os

ENV = "local"
print("environment for the project is ", ENV)

if ENV == "local":
    from .local import Config

SETTINGS = Config
