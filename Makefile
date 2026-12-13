CFLAGS = -O2 -Wall -Wextra -Werror -std=gnu11

scan: scan.c
	$(CC) $(CFLAGS) -o $@ $<

test: scan
	python3 test.py

measure: scan
	python3 measure.py

ui:
	python3 webui.py

.PHONY: test measure ui
