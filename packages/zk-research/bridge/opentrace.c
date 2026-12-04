// opentrace: runs a command under ptrace (Linux x86_64) and writes one JSON line for every
// open-like and exec-like system call that the command or any of its threads and children makes:
// open, openat, openat2, creat, open_by_handle_at, execve, execveat, with the path as passed, the
// path resolved against the caller's working directory or dirfd, the flags and the return value.
// Written because strace is not installed in the WSL2 image used here.
//
//   opentrace OUT.jsonl -- COMMAND [ARGS...]
// Exit status: the command's (128 + signal if a signal ended it); 125 if tracing failed.
//
// Build: gcc -O2 -Wall -Wextra -o opentrace opentrace.c
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/user.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef __x86_64__
#error "opentrace reads x86_64 registers"
#endif

#define MAXP 4096

struct Proc {
  pid_t pid;
  int in_call;
  long nr;
  char path[4096];
  char resolved[4096];
  long arg_flags;
};
static struct Proc procs[1024];
static int nprocs = 0;

static struct Proc *proc(pid_t pid) {
  for (int i = 0; i < nprocs; i++)
    if (procs[i].pid == pid) return &procs[i];
  if (nprocs == (int)(sizeof procs / sizeof procs[0])) return NULL;
  memset(&procs[nprocs], 0, sizeof procs[nprocs]);
  procs[nprocs].pid = pid;
  return &procs[nprocs++];
}

static void read_str(pid_t pid, unsigned long addr, char *buf, size_t max) {
  size_t i = 0;
  buf[0] = 0;
  if (!addr) {
    snprintf(buf, max, "(null)");
    return;
  }
  while (i + sizeof(long) < max) {
    errno = 0;
    long w = ptrace(PTRACE_PEEKDATA, pid, (void *)(addr + i), NULL);
    if (errno) break;
    memcpy(buf + i, &w, sizeof w);
    if (memchr(&w, 0, sizeof w)) return;
    i += sizeof w;
  }
  buf[i] = 0;
}

static void json_str(FILE *f, const char *s) {
  fputc('"', f);
  for (; *s; s++) {
    unsigned char c = (unsigned char)*s;
    if (c == '"' || c == '\\')
      fprintf(f, "\\%c", c);
    else if (c < 0x20)
      fprintf(f, "\\u%04x", c);
    else
      fputc(c, f);
  }
  fputc('"', f);
}

static void resolve(pid_t pid, long dirfd, const char *path, char *out, size_t max) {
  char link[64], base[4096];
  if (path[0] == '/') {
    snprintf(out, max, "%s", path);
    return;
  }
  if (dirfd == AT_FDCWD)
    snprintf(link, sizeof link, "/proc/%d/cwd", (int)pid);
  else
    snprintf(link, sizeof link, "/proc/%d/fd/%d", (int)pid, (int)dirfd);
  ssize_t n = readlink(link, base, sizeof base - 1);
  if (n < 0) {
    snprintf(out, max, "?/%s", path);
    return;
  }
  base[n] = 0;
  snprintf(out, max, "%s/%s", base, path);
}

static const char *name_of(long nr) {
  switch (nr) {
  case SYS_open: return "open";
  case SYS_openat: return "openat";
#ifdef SYS_openat2
  case SYS_openat2: return "openat2";
#endif
  case SYS_creat: return "creat";
  case SYS_open_by_handle_at: return "open_by_handle_at";
  case SYS_execve: return "execve";
  case SYS_execveat: return "execveat";
  default: return NULL;
  }
}

int main(int argc, char **argv) {
  if (argc < 4 || strcmp(argv[2], "--")) {
    fprintf(stderr, "usage: opentrace OUT.jsonl -- COMMAND [ARGS...]\n");
    return 125;
  }
  FILE *out = fopen(argv[1], "w");
  if (!out) {
    perror("opentrace: output");
    return 125;
  }
  pid_t child = fork();
  if (child < 0) {
    perror("opentrace: fork");
    return 125;
  }
  if (child == 0) {
    if (ptrace(PTRACE_TRACEME, 0, NULL, NULL) < 0) _exit(125);
    raise(SIGSTOP);
    execvp(argv[3], argv + 3);
    _exit(127);
  }
  int status;
  if (waitpid(child, &status, 0) < 0 || !WIFSTOPPED(status)) {
    fprintf(stderr, "opentrace: child did not stop\n");
    return 125;
  }
  long opts = PTRACE_O_TRACESYSGOOD | PTRACE_O_TRACEFORK | PTRACE_O_TRACEVFORK | PTRACE_O_TRACECLONE |
              PTRACE_O_TRACEEXEC | PTRACE_O_EXITKILL;
  if (ptrace(PTRACE_SETOPTIONS, child, NULL, (void *)opts) < 0) {
    perror("opentrace: setoptions");
    return 125;
  }
  proc(child);
  ptrace(PTRACE_SYSCALL, child, NULL, NULL);
  int child_code = 125, live = 1;
  long events = 0;
  while (live > 0) {
    pid_t pid = waitpid(-1, &status, __WALL);
    if (pid < 0) {
      if (errno == EINTR) continue;
      break;
    }
    if (WIFEXITED(status) || WIFSIGNALED(status)) {
      live--;
      if (pid == child) child_code = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
      continue;
    }
    if (!WIFSTOPPED(status)) continue;
    struct Proc *p = proc(pid);
    int sig = WSTOPSIG(status), deliver = 0;
    unsigned event = (unsigned)status >> 16;
    if (sig == (SIGTRAP | 0x80) && p) {
      struct user_regs_struct r;
      if (ptrace(PTRACE_GETREGS, pid, NULL, &r) == 0) {
        if (!p->in_call) {
          p->in_call = 1;
          p->nr = (long)r.orig_rax;
          p->path[0] = p->resolved[0] = 0;
          p->arg_flags = 0;
          long dirfd = AT_FDCWD;
          unsigned long a = 0;
          switch (p->nr) {
          case SYS_open: a = r.rdi; p->arg_flags = (long)r.rsi; break;
          case SYS_creat: a = r.rdi; p->arg_flags = O_CREAT | O_WRONLY | O_TRUNC; break;
          case SYS_execve: a = r.rdi; break;
          case SYS_openat: dirfd = (long)(int)r.rdi; a = r.rsi; p->arg_flags = (long)r.rdx; break;
#ifdef SYS_openat2
          case SYS_openat2: dirfd = (long)(int)r.rdi; a = r.rsi; break;
#endif
          case SYS_execveat: dirfd = (long)(int)r.rdi; a = r.rsi; break;
          case SYS_open_by_handle_at: break;
          default: p->nr = -p->nr - 1; break; // not one of ours
          }
          if (p->nr >= 0 && name_of(p->nr)) {
            if (a) read_str(pid, a, p->path, sizeof p->path);
            resolve(pid, dirfd, p->path, p->resolved, sizeof p->resolved);
          }
        } else {
          p->in_call = 0;
          if (p->nr >= 0 && name_of(p->nr)) {
            long ret = (long)r.rax;
            fprintf(out, "{\"pid\":%d,\"syscall\":\"%s\",\"path\":", (int)pid, name_of(p->nr));
            json_str(out, p->path);
            fprintf(out, ",\"resolved\":");
            json_str(out, p->resolved);
            fprintf(out, ",\"flags\":%ld,\"ret\":%ld}\n", p->arg_flags, ret);
            events++;
          }
        }
      }
    } else if (sig == SIGTRAP && event) {
      // fork, vfork, clone or exec event: the new process is traced already. An exec event
      // comes between the execve's entry and its exit.
      if (event == PTRACE_EVENT_FORK || event == PTRACE_EVENT_VFORK || event == PTRACE_EVENT_CLONE) {
        unsigned long np;
        if (ptrace(PTRACE_GETEVENTMSG, pid, NULL, &np) == 0 && proc((pid_t)np)) live++;
      }
    } else if (sig == SIGSTOP && p && p->nr == 0 && !p->in_call && pid != child) {
      // the first stop of a new thread or child
    } else {
      deliver = sig;
    }
    ptrace(PTRACE_SYSCALL, pid, NULL, (void *)(long)deliver);
  }
  fprintf(out, "{\"traced_command_exit\":%d,\"events\":%ld,\"processes_and_threads\":%d}\n", child_code, events, nprocs);
  fclose(out);
  return child_code;
}
