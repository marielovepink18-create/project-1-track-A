/*
 * ECSE 4320/6320 Track A, Project A1: CPU affinity x SMT/cache interference.
 *
 * One portable C file (Windows: MinGW gcc or MSVC; Linux: gcc/clang).
 *
 * Commands (first argument), all output is CSV on stdout:
 *   topo                      logical CPU -> physical core map and cache sizes
 *   chase   victim pointer-chase latency, optionally with an antagonist thread
 *           and/or unpinned background threads
 *       --size B      victim working set in bytes
 *       --cpu C       victim logical CPU (-1 = unpinned, let the OS schedule)
 *       --ant K       antagonist kind: none|alu|cache|mem   (default none)
 *       --ant-size B  antagonist working set (cache/mem kinds)
 *       --ant-cpu A   antagonist logical CPU (-1 = unpinned)
 *       --bg N        N extra unpinned ALU background threads (oversubscription)
 *       --ms T        measured time in ms (default 1000)
 *       --chunk-us U  length of one latency sample in microseconds (default 2000)
 *   pair    throughput of 1 or 2 identical threads pinned to the given CPUs
 *       --kind alu|chase|mem  --size B  --cpus a[,b]  --ms T
 *   check   self-tests (chase cycle validity, affinity actually applied)
 *
 * Methodology notes are in REPORT.md. Every timed region excludes allocation,
 * page faults (buffers are fully written first) and thread start-up (an
 * antagonist must report "running" and run for a warm-up period first).
 */
#ifdef _WIN32
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0601
#endif
#include <windows.h>
#else
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <time.h>
#include <unistd.h>
#endif
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LINE 64
#define MAXCPU 64

/* ------------------------------------------------------------------ platform */
static double now_ns(void) {
#ifdef _WIN32
  static LARGE_INTEGER f;
  LARGE_INTEGER c;
  if (!f.QuadPart) QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&c);
  return (double)c.QuadPart * 1e9 / (double)f.QuadPart;
#else
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return ts.tv_sec * 1e9 + ts.tv_nsec;
#endif
}

static int cur_cpu(void) {
#ifdef _WIN32
  return (int)GetCurrentProcessorNumber();
#else
  return sched_getcpu();
#endif
}

/* pin the calling thread; cpu < 0 = leave it to the OS */
static int pin_self(int cpu) {
  if (cpu < 0) return 0;
#ifdef _WIN32
  return SetThreadAffinityMask(GetCurrentThread(), (DWORD_PTR)1 << cpu) ? 0 : -1;
#else
  cpu_set_t s;
  CPU_ZERO(&s);
  CPU_SET(cpu, &s);
  return pthread_setaffinity_np(pthread_self(), sizeof s, &s);
#endif
}

static void sleep_ms(int ms) {
#ifdef _WIN32
  Sleep(ms);
#else
  usleep(ms * 1000);
#endif
}

static void *alloc_touch(size_t n) {
#ifdef _WIN32
  char *p = (char *)VirtualAlloc(NULL, n, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
#else
  char *p = NULL;
  if (posix_memalign((void **)&p, 4096, n)) p = NULL;
#endif
  if (!p) { fprintf(stderr, "allocation of %zu bytes failed\n", n); exit(2); }
  memset(p, 1, n); /* fault every page in before any timing */
  return p;
}

typedef void *(*thread_fn)(void *);
typedef struct { thread_fn fn; void *arg; } tramp_t;
#ifdef _WIN32
typedef HANDLE thr_t;
static DWORD WINAPI tramp(LPVOID a) { tramp_t *t = (tramp_t *)a; t->fn(t->arg); return 0; }
static thr_t thr_start(thread_fn fn, void *arg) {
  tramp_t *t = (tramp_t *)malloc(sizeof *t);
  t->fn = fn; t->arg = arg;
  return CreateThread(NULL, 0, tramp, t, 0, NULL);
}
static void thr_join(thr_t t) { WaitForSingleObject(t, INFINITE); CloseHandle(t); }
#else
typedef pthread_t thr_t;
static thr_t thr_start(thread_fn fn, void *arg) { pthread_t t; pthread_create(&t, NULL, fn, arg); return t; }
static void thr_join(thr_t t) { pthread_join(t, NULL); }
#endif

/* ------------------------------------------------------------------ topology */
static int ncpu;
static int core_of[MAXCPU];          /* logical cpu -> physical core id */
static long cache_l1d, cache_l2, cache_l3;

static void topo_init(void) {
  for (int i = 0; i < MAXCPU; i++) core_of[i] = i;
  const char *fake = getenv("A1_FAKE_SMT"); /* testing on a non-SMT box: "2" pairs cpus (0,1),(2,3).. */
#ifdef _WIN32
  SYSTEM_INFO si;
  GetSystemInfo(&si);
  ncpu = (int)si.dwNumberOfProcessors;
  DWORD len = 0;
  GetLogicalProcessorInformationEx(RelationAll, NULL, &len);
  char *buf = (char *)malloc(len);
  if (buf && GetLogicalProcessorInformationEx(RelationAll, (PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX)buf, &len)) {
    int core = 0;
    for (DWORD off = 0; off < len;) {
      PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX e = (PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX)(buf + off);
      if (e->Relationship == RelationProcessorCore) {
        KAFFINITY m = e->Processor.GroupMask[0].Mask;
        for (int c = 0; c < MAXCPU; c++) if (m & ((KAFFINITY)1 << c)) core_of[c] = core;
        core++;
      } else if (e->Relationship == RelationCache) {
        CACHE_RELATIONSHIP *cr = &e->Cache;
        if (cr->Level == 1 && (cr->Type == CacheData || cr->Type == CacheUnified)) cache_l1d = cr->CacheSize;
        if (cr->Level == 2) cache_l2 = cr->CacheSize;
        if (cr->Level == 3 && (long)cr->CacheSize > cache_l3) cache_l3 = cr->CacheSize;
      }
      off += e->Size;
    }
  }
  free(buf);
#else
  ncpu = (int)sysconf(_SC_NPROCESSORS_ONLN);
  for (int c = 0; c < ncpu && c < MAXCPU; c++) {
    char p[128];
    snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/topology/core_id", c);
    FILE *f = fopen(p, "r");
    if (f) { if (fscanf(f, "%d", &core_of[c]) != 1) core_of[c] = c; fclose(f); }
  }
  for (int idx = 0; idx < 8; idx++) {
    char p[128], type[32] = "";
    int lvl = 0;
    long sz = 0;
    char unit = 0;
    snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu0/cache/index%d/level", idx);
    FILE *f = fopen(p, "r");
    if (!f) break;
    if (fscanf(f, "%d", &lvl) != 1) lvl = 0;
    fclose(f);
    snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu0/cache/index%d/type", idx);
    if ((f = fopen(p, "r"))) { if (fscanf(f, "%31s", type) != 1) type[0] = 0; fclose(f); }
    snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu0/cache/index%d/size", idx);
    if ((f = fopen(p, "r"))) { if (fscanf(f, "%ld%c", &sz, &unit) < 1) sz = 0; fclose(f); }
    if (unit == 'K') sz <<= 10; else if (unit == 'M') sz <<= 20;
    if (lvl == 1 && strcmp(type, "Instruction")) cache_l1d = sz;
    if (lvl == 2) cache_l2 = sz;
    if (lvl == 3) cache_l3 = sz;
  }
#endif
  if (fake) {
    int k = atoi(fake);
    if (k > 1) for (int c = 0; c < ncpu; c++) core_of[c] = c / k;
  }
  if (ncpu > MAXCPU) ncpu = MAXCPU;
}

static int smt_sibling(int cpu) {
  for (int c = 0; c < ncpu; c++) if (c != cpu && core_of[c] == core_of[cpu]) return c;
  return -1;
}

/* ------------------------------------------------------------------ RNG */
static uint64_t rs = 0x9E3779B97F4A7C15ULL;
static uint64_t xr(void) { rs ^= rs >> 12; rs ^= rs << 25; rs ^= rs >> 27; return rs * 2685821657736338717ULL; }

/* ------------------------------------------------------------------ pointer chase */
/* One node per 64-byte line; node order = one random cycle (Sattolo), so each
 * load depends on the previous one and the hardware prefetcher cannot guess
 * the next address. Result: average load-to-use latency of the working set. */
typedef struct { char *buf; size_t n; char *p; } chase_t;

static void chase_build(chase_t *c, size_t size) {
  c->n = size / LINE;
  if (c->n < 2) c->n = 2;
  c->buf = (char *)alloc_touch(c->n * LINE);
  uint32_t *perm = (uint32_t *)malloc(c->n * sizeof *perm);
  for (size_t i = 0; i < c->n; i++) perm[i] = (uint32_t)i;
  for (size_t i = c->n - 1; i > 0; i--) {
    size_t j = (size_t)(xr() % i);
    uint32_t t = perm[i]; perm[i] = perm[j]; perm[j] = t;
  }
  for (size_t i = 0; i < c->n; i++)
    *(char **)(c->buf + (size_t)perm[i] * LINE) = c->buf + (size_t)perm[(i + 1) % c->n] * LINE;
  c->p = c->buf + (size_t)perm[0] * LINE;
  free(perm);
}

static int chase_verify(chase_t *c) { /* n steps visit n distinct lines and return to start */
  unsigned char *seen = (unsigned char *)calloc(c->n, 1);
  char *p = c->p;
  int ok = 1;
  for (size_t i = 0; i < c->n && ok; i++) {
    size_t k = (size_t)(p - c->buf) / LINE;
    if (k >= c->n || seen[k]) ok = 0; else seen[k] = 1;
    p = *(char **)p;
  }
  free(seen);
  return ok && p == c->p;
}

static char *walk(char *p, uint64_t steps) {
  while (steps >= 8) {
    p = *(char **)p; p = *(char **)p; p = *(char **)p; p = *(char **)p;
    p = *(char **)p; p = *(char **)p; p = *(char **)p; p = *(char **)p;
    steps -= 8;
  }
  while (steps--) p = *(char **)p;
  return p;
}

/* ------------------------------------------------------------------ antagonists */
typedef struct {
  const char *kind;
  int cpu;
  size_t size;
  volatile int stop, running;
  volatile int where;          /* last logical cpu this thread ran on */
  volatile uint64_t work;      /* progress counter (throughput) */
  double secs;                 /* pair mode: measured seconds */
} ant_t;

static volatile uint64_t g_sink;

/* integer ALU: 4 independent multiply-add chains, no memory traffic */
static uint64_t alu_burst(uint64_t x[4], int iters) {
  for (int i = 0; i < iters; i++) {
    x[0] = x[0] * 6364136223846793005ULL + 1; x[1] = x[1] * 6364136223846793005ULL + 3;
    x[2] = x[2] * 6364136223846793005ULL + 5; x[3] = x[3] * 6364136223846793005ULL + 7;
    x[0] ^= x[0] >> 17; x[1] ^= x[1] >> 19; x[2] ^= x[2] >> 23; x[3] ^= x[3] >> 29;
  }
  return x[0] ^ x[1] ^ x[2] ^ x[3];
}

/* streaming read-modify-write over a buffer; size picks the cache level it lives in */
static void stream_pass(uint64_t *a, size_t n) {
  for (size_t i = 0; i < n; i += 8) { a[i] += 1; a[i + 1] += 1; a[i + 2] += 1; a[i + 3] += 1;
                                      a[i + 4] += 1; a[i + 5] += 1; a[i + 6] += 1; a[i + 7] += 1; }
}

static void *ant_main(void *arg) {
  ant_t *a = (ant_t *)arg;
  pin_self(a->cpu);
  uint64_t x[4] = {1, 2, 3, 4};
  uint64_t *buf = NULL;
  size_t n = 0;
  chase_t ch = {0};
  if (!strcmp(a->kind, "cache") || !strcmp(a->kind, "mem")) {
    n = a->size / 8; n -= n % 8; if (n < 8) n = 8;
    buf = (uint64_t *)alloc_touch(n * 8);
  } else if (!strcmp(a->kind, "chase")) {
    chase_build(&ch, a->size);
  }
  a->running = 1;
  double t0 = now_ns();
  uint64_t w = 0;
  while (!a->stop) {
    if (!strcmp(a->kind, "alu")) { g_sink += alu_burst(x, 4096); w += 4096; }
    else if (buf) { stream_pass(buf, n); w += n * 8; }        /* bytes */
    else if (ch.buf) { ch.p = walk(ch.p, 1 << 14); w += 1 << 14; } /* loads */
    a->where = cur_cpu();
    a->work = w;
  }
  a->secs = (now_ns() - t0) / 1e9;
  if (ch.p) g_sink += (uint64_t)(uintptr_t)ch.p;
  return NULL;
}

static int cmp_d(const void *a, const void *b) {
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}

/* ------------------------------------------------------------------ args */
typedef struct {
  size_t size, ant_size;
  int cpu, ant_cpu, bg;
  const char *ant, *kind, *cpus;
  double ms, chunk_us;
  uint64_t seed;
} args_t;

static void parse(args_t *a, int argc, char **argv) {
  a->size = 1 << 20; a->ant_size = 64 << 20; a->cpu = 1; a->ant_cpu = -1; a->bg = 0;
  a->ant = "none"; a->kind = "alu"; a->cpus = "1"; a->ms = 1000; a->chunk_us = 2000; a->seed = 1;
  for (int i = 2; i + 1 < argc; i += 2) {
    const char *k = argv[i], *v = argv[i + 1];
    if (!strcmp(k, "--size")) a->size = (size_t)strtoull(v, 0, 0);
    else if (!strcmp(k, "--ant-size")) a->ant_size = (size_t)strtoull(v, 0, 0);
    else if (!strcmp(k, "--cpu")) a->cpu = atoi(v);
    else if (!strcmp(k, "--ant-cpu")) a->ant_cpu = atoi(v);
    else if (!strcmp(k, "--bg")) a->bg = atoi(v);
    else if (!strcmp(k, "--ant")) a->ant = v;
    else if (!strcmp(k, "--kind")) a->kind = v;
    else if (!strcmp(k, "--cpus")) a->cpus = v;
    else if (!strcmp(k, "--ms")) a->ms = atof(v);
    else if (!strcmp(k, "--chunk-us")) a->chunk_us = atof(v);
    else if (!strcmp(k, "--seed")) a->seed = strtoull(v, 0, 0);
    else { fprintf(stderr, "unknown option %s\n", k); exit(1); }
  }
  rs ^= a->seed * 0xD1B54A32D192ED03ULL;
}

/* ------------------------------------------------------------------ commands */
static void cmd_topo(void) {
  printf("ncpu,%d\nl1d,%ld\nl2,%ld\nl3,%ld\n", ncpu, cache_l1d, cache_l2, cache_l3);
  for (int c = 0; c < ncpu; c++) printf("cpu,%d,core,%d,sibling,%d\n", c, core_of[c], smt_sibling(c));
}

/* Victim: pointer chase on --cpu, sampled in chunks of ~chunk_us.
 * Output row: size,cpu,ant,ant_size,ant_cpu,bg,median_ns,mean_ns,p95_ns,p99_ns,max_ns,
 *             chunks,victim_cpu_changes,victim_distinct_cpus,frac_same_core,frac_on_sibling,ant_work_rate */
static void cmd_chase(args_t *a) {
  chase_t c;
  chase_build(&c, a->size);
  if (!chase_verify(&c)) { fprintf(stderr, "chase verification FAILED\n"); exit(3); }
  pin_self(a->cpu);

  ant_t ant = {0};
  thr_t th = 0;
  int have_ant = strcmp(a->ant, "none") != 0;
  if (have_ant) {
    ant.kind = a->ant; ant.cpu = a->ant_cpu; ant.size = a->ant_size; ant.where = -1;
    th = thr_start(ant_main, &ant);
    while (!ant.running) sleep_ms(1);
  }
  ant_t *bg = (ant_t *)calloc(a->bg > 0 ? a->bg : 1, sizeof *bg);
  thr_t *bgt = (thr_t *)calloc(a->bg > 0 ? a->bg : 1, sizeof *bgt);
  for (int i = 0; i < a->bg; i++) {
    bg[i].kind = "alu"; bg[i].cpu = -1; bg[i].where = -1;
    bgt[i] = thr_start(ant_main, &bg[i]);
  }
  for (int i = 0; i < a->bg; i++) while (!bg[i].running) sleep_ms(1);

  /* warm-up: one lap of the cycle (bounded) + 100 ms with the antagonist running */
  c.p = walk(c.p, c.n < 20000000 ? c.n : 20000000);
  double tw = now_ns();
  uint64_t steps = 1024;
  while (now_ns() - tw < 100e6) { c.p = walk(c.p, steps); }
  /* calibrate steps per chunk */
  double t0 = now_ns();
  c.p = walk(c.p, 1 << 16);
  double per = (now_ns() - t0) / (1 << 16);
  steps = (uint64_t)(a->chunk_us * 1e3 / (per > 0.05 ? per : 0.05));
  if (steps < 256) steps = 256;

  int maxchunks = (int)(a->ms * 1e3 / a->chunk_us * 4) + 16;
  double *lat = (double *)malloc(maxchunks * sizeof *lat);
  int nch = 0, changes = 0, prev = cur_cpu(), same = 0, sib = 0, samples = 0;
  uint64_t seen = 0; /* bitmask of cpus the victim ran on */
  uint64_t w0 = ant.work;
  double tstart = now_ns(), tend = tstart + a->ms * 1e6;
  while (nch < maxchunks) {
    double s = now_ns();
    c.p = walk(c.p, steps);
    double e = now_ns();
    lat[nch++] = (e - s) / steps;
    int me = cur_cpu();
    if (me != prev) changes++;
    prev = me;
    seen |= (uint64_t)1 << (me & 63);
    if (have_ant && ant.where >= 0) {
      samples++;
      if (core_of[ant.where] == core_of[me]) { same++; if (ant.where != me) sib++; }
    }
    if (e >= tend) break;
  }
  double tsec = (now_ns() - tstart) / 1e9;
  double rate = have_ant ? (double)(ant.work - w0) / tsec : 0;
  ant.stop = 1;
  for (int i = 0; i < a->bg; i++) bg[i].stop = 1;
  if (have_ant) thr_join(th);
  for (int i = 0; i < a->bg; i++) thr_join(bgt[i]);

  double sum = 0;
  for (int i = 0; i < nch; i++) sum += lat[i];
  qsort(lat, nch, sizeof *lat, cmp_d);
  int distinct = 0;
  for (int i = 0; i < 64; i++) distinct += (int)((seen >> i) & 1);
  printf("%zu,%d,%s,%zu,%d,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%d,%d,%d,%.3f,%.3f,%.4g\n", a->size, a->cpu, a->ant,
         have_ant ? a->ant_size : 0, have_ant ? a->ant_cpu : -2, a->bg, lat[nch / 2], sum / nch,
         lat[(int)(nch * 0.95)], lat[(int)(nch * 0.99)], lat[nch - 1], nch, changes, distinct,
         samples ? (double)same / samples : -1.0, samples ? (double)sib / samples : -1.0, rate);
  g_sink += (uint64_t)(uintptr_t)c.p;
}

/* Throughput of 1-2 identical threads pinned to --cpus. Units per kind:
 * alu: iterations/s, chase: loads/s, mem: bytes/s.
 * Output row: kind,size,cpus,nthreads,rate_thread0,rate_thread1,total_rate,cpu_thread0,cpu_thread1 */
static void cmd_pair(args_t *a) {
  int cpu[2], nt = 0;
  char tmp[64];
  strncpy(tmp, a->cpus, sizeof tmp - 1);
  tmp[sizeof tmp - 1] = 0;
  for (char *tok = strtok(tmp, ",+"); tok && nt < 2; tok = strtok(NULL, ",+")) cpu[nt++] = atoi(tok);
  ant_t t[2];
  thr_t th[2];
  memset(t, 0, sizeof t);
  for (int i = 0; i < nt; i++) {
    t[i].kind = a->kind; t[i].cpu = cpu[i]; t[i].size = a->size; t[i].where = -1;
    th[i] = thr_start(ant_main, &t[i]);
  }
  for (int i = 0; i < nt; i++) while (!t[i].running) sleep_ms(1);
  sleep_ms(100); /* warm-up */
  uint64_t w0[2] = {t[0].work, nt > 1 ? t[1].work : 0};
  double s = now_ns();
  sleep_ms((int)a->ms);
  uint64_t w1[2] = {t[0].work, nt > 1 ? t[1].work : 0};
  double dt = (now_ns() - s) / 1e9;
  int where[2] = {t[0].where, nt > 1 ? t[1].where : -1};
  for (int i = 0; i < nt; i++) t[i].stop = 1;
  for (int i = 0; i < nt; i++) thr_join(th[i]);
  double r0 = (double)(w1[0] - w0[0]) / dt, r1 = nt > 1 ? (double)(w1[1] - w0[1]) / dt : 0;
  char cpus_out[64];
  snprintf(cpus_out, sizeof cpus_out, "%d%s%d", cpu[0], nt > 1 ? "+" : "", nt > 1 ? cpu[1] : 0);
  if (nt == 1) snprintf(cpus_out, sizeof cpus_out, "%d", cpu[0]);
  printf("%s,%zu,%s,%d,%.6g,%.6g,%.6g,%d,%d\n", a->kind, a->size, cpus_out, nt, r0, r1, r0 + r1, where[0], where[1]);
}

static int cmd_check(void) {
  int fails = 0;
  for (int s = 1; s <= 3; s++) {
    size_t sizes[] = {4096, 64 << 10, 3 << 20};
    for (int i = 0; i < 3; i++) {
      chase_t c;
      rs = 0x1234567ULL * s + i;
      chase_build(&c, sizes[i]);
      int ok = chase_verify(&c);
      printf("%s chase cycle valid, size=%zu seed=%d\n", ok ? "PASS" : "FAIL", sizes[i], s);
      fails += !ok;
    }
  }
  for (int cpu = 0; cpu < ncpu; cpu++) {
    pin_self(cpu);
    int okc = 1;
    for (int k = 0; k < 1000; k++) { g_sink += k; if (cur_cpu() != cpu) okc = 0; }
    printf("%s pinned thread stays on cpu %d\n", okc ? "PASS" : "FAIL", cpu);
    fails += !okc;
  }
  int sib = 0;
  for (int c = 0; c < ncpu; c++) sib += smt_sibling(c) >= 0;
  printf("%s topology: %d of %d logical cpus have an SMT sibling (0 is fine on a non-SMT machine)\n",
         sib == 0 || sib == ncpu ? "PASS" : "WARN", sib, ncpu);
  printf("%s cache sizes detected: L1d=%ld L2=%ld L3=%ld\n", cache_l1d > 0 && cache_l2 > 0 ? "PASS" : "WARN",
         cache_l1d, cache_l2, cache_l3);
  printf("\n%d failure(s)\n", fails);
  return fails ? 1 : 0;
}

int main(int argc, char **argv) {
  if (argc < 2) { fprintf(stderr, "usage: a1bench {topo|chase|pair|check} [options]\n"); return 1; }
  topo_init();
  args_t a;
  parse(&a, argc, argv);
  if (a.cpu >= ncpu || a.ant_cpu >= ncpu) { fprintf(stderr, "cpu index out of range (ncpu=%d)\n", ncpu); return 1; }
  if (!strcmp(argv[1], "topo")) cmd_topo();
  else if (!strcmp(argv[1], "chase")) cmd_chase(&a);
  else if (!strcmp(argv[1], "pair")) cmd_pair(&a);
  else if (!strcmp(argv[1], "check")) return cmd_check();
  else { fprintf(stderr, "unknown command %s\n", argv[1]); return 1; }
  fflush(stdout);
  return 0;
}
