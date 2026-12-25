#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Tuomas Halonen
#
# RCCE (Really Cool Chess Engine) is free software: you can redistribute it
# and/or modify it under the terms of the GNU Affero General Public License
# as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# RCCE is distributed in the hope that it will be useful, but WITHOUT ANY
# WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License for
# more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with RCCE. If not, see <https://www.gnu.org/licenses/>.
"""Entry point: create the parts of RCCE and start the UCI loop."""

from pathlib import Path
import sys
from commenttrigger import CommentTrigger
from eval import Evaluator
from search import Searcher
from uci import UCI

# Look next to this file, because a GUI may start the engine from elsewhere.
if getattr(sys, "frozen", False):  # running as a PyInstaller build
    HERE = Path(sys.executable).resolve().parent
else:
    HERE = Path(__file__).resolve().parent
COMMENTS_FILE = HERE / "comments.txt"
MAX_DEPTH = 8  # in plies


def main() -> None:
    evaluator = Evaluator()
    searcher = Searcher(evaluator, max_depth=MAX_DEPTH)
    commenter = CommentTrigger(COMMENTS_FILE)
    UCI(searcher, commenter).run()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass  # Ctrl+C exits quietly
