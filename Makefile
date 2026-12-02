OXT := dist/QuranInsert.oxt
EXT_ID := org.quraninsert.writer

.PHONY: build install uninstall reinstall test clean

build:
	python3 tools/build.py

# Close LibreOffice before installing; it only loads extensions at startup.
install: build
	unopkg add --force $(OXT)

uninstall:
	unopkg remove $(EXT_ID)

reinstall: uninstall install

test: build
	python3 tests/test_search.py
	python3 tests/test_headless.py

clean:
	rm -rf dist
