# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
from unittest.mock import MagicMock

class MockCredentials:
    def __init__(self):
        self.quota_project_id = None
        self.project_id = "mock-project"
        self.token = "mock-token"
        self.expired = False
        self.signer = None
        self.service_account_email = None
        self.valid = True

    def refresh(self, request):
        pass

    def apply(self, headers, token=None):
        pass

    def before_request(self, request, method, url, headers):
        pass

# Mock google.auth and google.cloud.logging BEFORE importing agent/app components
try:
    import google.auth
    google.auth.default = MagicMock(return_value=(MockCredentials(), "mock-project"))
except ImportError:
    pass

try:
    import google.cloud.logging
    google.cloud.logging.Client = MagicMock()
except ImportError:
    pass

# Ensure INTEGRATION_TEST is set to TRUE during tests
os.environ["INTEGRATION_TEST"] = "TRUE"
