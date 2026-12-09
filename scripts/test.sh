#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 -m unittest discover -s tests -p 'test_*.py' -v
mkdir -p .build/swift-cache
swiftc -module-cache-path .build/swift-cache ios/Plate/Models.swift tests/StateTests.swift -o .build/state-tests
.build/state-tests
swiftc -module-cache-path .build/swift-cache ios/Plate/Models.swift tests/RemoteSyncTests.swift -o .build/remote-sync-tests
.build/remote-sync-tests
