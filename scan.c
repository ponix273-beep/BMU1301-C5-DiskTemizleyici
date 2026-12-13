#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <fts.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

struct linux_dirent64 {
    uint64_t ino;
    int64_t off;
    unsigned short reclen;
    unsigned char type;
    char name[];
};

static dev_t device;
static int failed;

static void problem(const char *path) {
    fprintf(stderr, "%s: %s\n", path, strerror(errno));
    failed = 1;
}

/* NUL ayırıcı, satır sonu içeren dosya adlarını da korur. */
static void report(const char *path, const struct stat *st) {
    if (S_ISREG(st->st_mode) && st->st_dev == device)
        printf("%lu %lu %lu %ld %ld %s%c", (unsigned long)st->st_dev,
               st->st_ino, st->st_nlink, st->st_size, st->st_blocks, path, 0);
}

static void scan_fts(char *root) {
    char *paths[] = {root, NULL};
    FTS *tree = fts_open(paths, FTS_PHYSICAL | FTS_NOCHDIR | FTS_XDEV, NULL);
    if (!tree) {
        problem(root);
        return;
    }
    for (;;) {
        errno = 0;
        FTSENT *item = fts_read(tree);
        if (!item) {
            if (errno) problem(root);
            break;
        }
        if (item->fts_info == FTS_F)
            report(item->fts_path, item->fts_statp);
        if (item->fts_info == FTS_ERR || item->fts_info == FTS_DNR ||
            item->fts_info == FTS_NS) {
            errno = item->fts_errno;
            problem(item->fts_path);
        }
    }
    fts_close(tree);
}

static void scan_fd(int fd, const char *path) {
    char *buffer = malloc(32768);
    if (!buffer) {
        problem(path);
        return;
    }
    for (;;) {
        long size = syscall(SYS_getdents64, fd, buffer, 32768);
        if (size < 0 && errno == EINTR) continue;
        if (size < 0) problem(path);
        if (size <= 0) break;
        for (long pos = 0; pos < size;) {
            struct linux_dirent64 *entry = (void *)(buffer + pos);
            pos += entry->reclen;
            char *name = entry->name;
            if (!strcmp(name, ".") || !strcmp(name, "..")) continue;
            char *full;
            if (asprintf(&full, "%s/%s", path, name) < 0) {
                problem(path);
                continue;
            }
            struct stat st;
            if (fstatat(fd, name, &st, AT_SYMLINK_NOFOLLOW) < 0) {
                problem(full);
            } else if (st.st_dev == device && S_ISDIR(st.st_mode)) {
                int child = openat(fd, name, O_DIRECTORY | O_NOFOLLOW | O_RDONLY);
                if (child < 0) problem(full);
                else {
                    scan_fd(child, full);
                    close(child);
                }
            } else {
                report(full, &st);
            }
            free(full);
        }
    }
    free(buffer);
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    struct stat st;
    if (lstat(argv[2], &st) < 0 || !S_ISDIR(st.st_mode)) return 2;
    device = st.st_dev;
    if (!strcmp(argv[1], "fts")) scan_fts(argv[2]);
    else if (!strcmp(argv[1], "getdents")) {
        int fd = open(argv[2], O_DIRECTORY | O_RDONLY | O_NOFOLLOW);
        if (fd < 0) problem(argv[2]);
        else {
            scan_fd(fd, argv[2]);
            close(fd);
        }
    } else return 2;
    return failed || fflush(stdout) == EOF;
}
