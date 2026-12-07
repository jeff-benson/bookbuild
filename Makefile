BOOK ?= examples/tech-manual

.PHONY: build preflight interior cover epub listing new clean help test web

help:
	@echo "make build BOOK=examples/tech-manual   # everything + preflight"
	@echo "make interior | cover | epub | listing | preflight"
	@echo "make new BOOK=books/my-book PROFILE=tech TITLE='My Book' AUTHOR='Me'"
	@echo "make web                               # http://127.0.0.1:8787"
	@echo "make test                              # web + pipeline smoke tests"
	@echo "make clean BOOK=examples/tech-manual"

build:
	./bookbuild.sh build "$(BOOK)"

interior:
	./bookbuild.sh interior "$(BOOK)"

cover:
	./bookbuild.sh cover "$(BOOK)"

epub:
	./bookbuild.sh epub "$(BOOK)"

listing:
	./bookbuild.sh listing "$(BOOK)"

preflight:
	./bookbuild.sh preflight "$(BOOK)"

new:
	./bookbuild.sh new "$(BOOK)" --profile "$(or $(PROFILE),tech)" \
		--title "$(or $(TITLE),Untitled)" --author "$(or $(AUTHOR),Anonymous)"

test:
	.venv/bin/python -m unittest discover -s tests -v

web:
	./bookbuild.sh web

clean:
	rm -rf "$(BOOK)/build"
