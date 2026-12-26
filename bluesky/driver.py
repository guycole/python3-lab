#
# Title: driver.py
# Description: 
# Development Environment: Ubuntu 22.04.5 LTS/python 3.10.12
# Author: G.S. Cole (guycole at gmail dot com)
#

import datetime
import json
import logging
import socket
import sys
import time
import uuid
from xmlrpc import client
import zoneinfo

from atproto import Client

from httpx import post
import yaml
from yaml.loader import SafeLoader

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("bluesky")


class Driver:
    def __init__(self, args: dict[str, any]):
        self.account_name = args['accountName']
        self.application_password = args['applicationPassword']

    def execute(self) -> None:
        logger.info(f"driver")

        # Initialize the client
        client = Client()

        # Log in using your Bluesky handle and App Password
        client.login(self.account_name, self.application_password)

        # Send a basic post
        post = client.send_post(text='of all the fishies in the sea the mermaid is the one for me')
        print(f"Post successful! CID: {post.cid}")

#
# argv[1] = configuration filename
# MellowCoyote redacted
#
if __name__ == "__main__":
    if len(sys.argv) > 1:
        file_name = sys.argv[1]
    else:
        file_name = "config.yaml"

    with open(file_name, "r") as in_file:
        try:
            configuration = yaml.load(in_file, Loader=SafeLoader)
            driver = Driver(configuration)
            driver.execute()
        except yaml.YAMLError as error:
            print(error)

# ;;; Local Variables: ***
# ;;; mode:python ***
# ;;; End: ***
