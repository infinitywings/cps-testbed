#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
/* Native input-event adapter for the installed OpenModelica 1.27.1 ABI.
 * Original project code; forwards the unmodified installed OPC UA server.
 * No process state, clock, receipt or physical parameter is assigned here.
 * One model/server instance per native process is deliberately supported.
 */
#include <dlfcn.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "openmodelica_func.h"
#include "simulation/solver/model_help.h"
#include "simulation/solver/events.h"
#include "simulation/solver/dassl.h"
/* Exported in 1.27.1 events.c but absent from its public header. */
extern void saveZeroCrossingsAfterEvent(DATA*, threadData_t*);

typedef struct {
  DATA *data;
  struct OpenModelicaGeneratedFunctionCallbacks *original;
  struct OpenModelicaGeneratedFunctionCallbacks callbacks;
  threadData_t *thread;
  pthread_t solver_thread;
  void *library, *server;
  void *(*init)(DATA*, double, double, const char*, void (*)(DATA*, double), int);
  void (*wait)(void*);
  void (*deinit)(void*);
  int (*update)(void*, double, int*);
  DASSL_DATA *dassl;
  int (*saved_jacobian)(double*,double*,double*,double*,double*,double*,double*,double*,double*,int*);
  FILE *jac_probe;
  unsigned jac_probe_calls;
  /* Optional time-gated capture: first actual Jacobian at or after each listed time. */
  double jac_times[8];
  unsigned jac_time_count, jac_time_next;
  int nominal_floor;
  double *shadow_weights;
} Bridge;

static Bridge *active = NULL;
static FILE *rhs_probe = NULL;
static unsigned rhs_probe_calls = 0;

/* Counter-only branch diagnostic: reads existing callback values, never full
 * state vectors, and adds no evaluations or writes. A signal is x[a]-x[b]
 * (b<0 means zero). Sign changes are counted between consecutive ODE-context
 * callbacks, as in the offline reader of the first 1000 callbacks.
 */
#define BRANCH_SIGNALS 8
#define BRANCH_CONTEXTS 8
static void fail(const char *message);
typedef struct {
  unsigned long long calls,by_context[BRANCH_CONTEXTS],jacobian_bursts,retry_bursts,ode_calls;
  unsigned long long sign_changes[BRANCH_SIGNALS],positive[BRANCH_SIGNALS];
  double minimum[BRANCH_SIGNALS],maximum[BRANCH_SIGNALS];
} BranchWindow;
static FILE *branch_out = NULL, *branch_retries = NULL;
static BranchWindow *branch_windows = NULL;
static long branch_window_count = 0, branch_signal_count = 0, branch_emitted = -1;
static long branch_a[BRANCH_SIGNALS], branch_b[BRANCH_SIGNALS];
static int branch_last_sign[BRANCH_SIGNALS], branch_previous_context = -1;
static unsigned long long branch_calls = 0, branch_retry_lines = 0;
static double branch_window_s = 0.1, branch_latest_burst = -1.0;

static void branch_emit(int final) {
  fprintf(branch_out,"{\"final\":%s,\"calls\":%llu,\"latest_burst_time_s\":%.17g,\"windows\":[",final?"true":"false",branch_calls,branch_latest_burst);
  for (long w=0;w<branch_window_count;w++) {
    BranchWindow *v=&branch_windows[w];
    fprintf(branch_out,"%s{\"window\":%ld,\"calls\":%llu,\"ode_calls\":%llu,\"jacobian_bursts\":%llu,\"retry_bursts\":%llu,\"by_context\":[",
        w?",":"",w,v->calls,v->ode_calls,v->jacobian_bursts,v->retry_bursts);
    for (int c=0;c<BRANCH_CONTEXTS;c++) fprintf(branch_out,"%s%llu",c?",":"",v->by_context[c]);
    fputs("],\"signals\":[",branch_out);
    for (long s=0;s<branch_signal_count;s++)
      fprintf(branch_out,"%s{\"sign_changes\":%llu,\"positive_ode_calls\":%llu,\"minimum\":%.17g,\"maximum\":%.17g}",s?",":"",
          v->sign_changes[s],v->positive[s],v->ode_calls?v->minimum[s]:0.0,v->ode_calls?v->maximum[s]:0.0);
    fputs("]}",branch_out);
  }
  fputs("]}\n",branch_out);fflush(branch_out);
}

static void record_branch(DATA *data) {
  if (!branch_out) return;
  double t=data->localData[0]->timeValue;const double *x=data->localData[0]->realVars;
  int context=data->simulationInfo->currentContext;
  long w=(long)floor(t/branch_window_s);
  if (w<0) w=0;
  if (w>=branch_window_count) w=branch_window_count-1;
  BranchWindow *v=&branch_windows[w];
  v->calls++;branch_calls++;
  if (context>=0 && context<BRANCH_CONTEXTS) v->by_context[context]++;
  if (context==CONTEXT_JACOBIAN && branch_previous_context!=CONTEXT_JACOBIAN) {
    v->jacobian_bursts++;
    if (t<branch_latest_burst) {
      v->retry_bursts++;
      if (branch_retry_lines<100000) {fprintf(branch_retries,"%.17g,%llu\n",t,branch_calls);branch_retry_lines++;}
    } else branch_latest_burst=t;
  }
  branch_previous_context=context;
  if (context==CONTEXT_ODE) {
    for (long s=0;s<branch_signal_count;s++) {
      double value=x[branch_a[s]]-(branch_b[s]>=0?x[branch_b[s]]:0.0);int sign=value>0?1:-1;
      if (!v->ode_calls || value<v->minimum[s]) v->minimum[s]=value;
      if (!v->ode_calls || value>v->maximum[s]) v->maximum[s]=value;
      if (sign>0) v->positive[s]++;
      if (branch_last_sign[s] && branch_last_sign[s]!=sign) v->sign_changes[s]++;
      branch_last_sign[s]=sign;
    }
    v->ode_calls++;
  }
  if (w>branch_emitted || branch_calls%20000==0) {
    if (w>branch_emitted) branch_emitted=w;
    fflush(branch_retries);branch_emit(0);
  }
}

static void open_branch_counter(DATA *data, const char *path) {
  const char *signals=getenv("CPS_NATIVE_BRANCH_SIGNALS"),*windows=getenv("CPS_NATIVE_BRANCH_WINDOWS");
  if (!signals || !windows) fail("branch counter requires signals and windows");
  branch_window_count=strtol(windows,NULL,10);
  if (branch_window_count<1 || branch_window_count>10000) fail("unsupported branch window count");
  const char *cursor=signals;
  while (*cursor) {
    char *end;
    if (branch_signal_count>=BRANCH_SIGNALS) fail("too many branch signals");
    branch_a[branch_signal_count]=strtol(cursor,&end,10);
    if (end==cursor || *end!=':') fail("malformed branch signal");
    cursor=end+1;branch_b[branch_signal_count]=strtol(cursor,&end,10);
    if (end==cursor) fail("malformed branch signal");
    if (branch_a[branch_signal_count]<0 || branch_a[branch_signal_count]>=data->modelData->nStates ||
        branch_b[branch_signal_count]>=data->modelData->nStates) fail("branch signal outside states");
    branch_signal_count++;cursor=end;
    if (*cursor==',') cursor++; else if (*cursor) fail("malformed branch signal list");
  }
  if (!branch_signal_count) fail("branch counter requires a signal");
  branch_windows=calloc(branch_window_count,sizeof(*branch_windows));
  if (!branch_windows) fail("branch counter allocation failed");
  size_t length=strlen(path);char *retries=malloc(length+16);
  if (!retries) fail("branch counter allocation failed");
  snprintf(retries,length+16,"%s.retries.csv",path);
  branch_out=fopen(path,"wx");branch_retries=fopen(retries,"wx");free(retries);
  if (!branch_out || !branch_retries) fail("fresh branch counter files required");
  fputs("time_s,callback\n",branch_retries);
  fprintf(stderr,"CPS_INPUT_BRANCH_COUNTER states=%ld signals=%ld windows=%ld window_s=%.17g\n",
      data->modelData->nStates,branch_signal_count,branch_window_count,branch_window_s);
}

static void record_rhs(DATA *data) {
  if (!rhs_probe) return;
  fprintf(rhs_probe,"%.17g,%d,%d,%d,%d,%d",data->localData[0]->timeValue,
      data->simulationInfo->discreteCall,data->simulationInfo->initial,
      data->simulationInfo->currentContext,data->simulationInfo->currentContextOld,data->simulationInfo->sampleActivated);
  for (long i=0;i<data->modelData->nInputVars;i++) fprintf(rhs_probe,",%.17g",data->simulationInfo->inputVars[i]);
  for (long i=0;i<2*data->modelData->nStates;i++) fprintf(rhs_probe,",%.17g",data->localData[0]->realVars[i]);
  fputc('\n',rhs_probe);
  if (++rhs_probe_calls>=1000) {fclose(rhs_probe);rhs_probe=NULL;}
}

static void fail(const char *message) {
  fprintf(stderr, "CPS_INPUT_BRIDGE_FATAL %s\n", message);
  abort();
}

static unsigned long long fingerprint(const double *values, size_t n) {
  const unsigned char *bytes=(const unsigned char*)values;
  unsigned long long result=1469598103934665603ULL;
  for (size_t i=0;i<n*sizeof(double);i++) {result^=bytes[i];result*=1099511628211ULL;}
  return result;
}

static void vector_json(FILE *out, const double *values, long n) {
  fputc('[',out);
  for(long i=0;i<n;i++) fprintf(out,"%s%.17g",i?",":"",values[i]);
  fputc(']',out);
}

static int jacobian(double *t,double *y,double *yp,double *delta,double *pd,
    double *cj,double *h,double *wt,double *rpar,int *ipar) {
  Bridge *b=active;long n=b->dassl->N;
  unsigned long long original_y=fingerprint(y,n),original_yp=fingerprint(yp,n);
  int before=b->data->simulationInfo->currentContext;
  unsigned long long original_weights=fingerprint(wt,n);
  double *jac_weights=wt;long floor_columns=0;
  if (b->nominal_floor) {
    jac_weights=b->shadow_weights;
    for(long i=0;i<n;i++) {
      double inverse=fabs(1.0/wt[i]);
      double nominal=b->dassl->atol[i]/b->dassl->rtol[i];
      double scale=fmax(fabs(y[i]),fabs(*h*yp[i]));
      jac_weights[i]=wt[i];
      if (scale<=inverse && nominal>inverse) {jac_weights[i]=1.0/nominal;floor_columns++;}
    }
  }
  int result=b->saved_jacobian(t,y,yp,delta,pd,cj,h,jac_weights,rpar,ipar);
  if (!b->jac_probe) return result;
  if (b->jac_time_count && *t<b->jac_times[b->jac_time_next]) return result;
  unsigned long long matrix=fingerprint(pd,n*n),state=fingerprint(y,n),derivative=fingerprint(yp,n);
  fprintf(b->jac_probe,"{\"sequence\":%u,\"time_s\":%.17g,\"n\":%ld,\"h\":%.17g,\"cj\":%.17g,\"return_code\":%d,\"context_before\":%d,\"context_after\":%d,\"old_context_after\":%d,\"original_restored_y\":%s,\"original_restored_yp\":%s,\"storage\":\"column-major-unshifted-df-dy\",\"y\":",
      ++b->jac_probe_calls,*t,n,*h,*cj,result,before,b->data->simulationInfo->currentContext,
      b->data->simulationInfo->currentContextOld,original_y==state?"true":"false",original_yp==derivative?"true":"false");
  vector_json(b->jac_probe,y,n);fputs(",\"yp\":",b->jac_probe);vector_json(b->jac_probe,yp,n);
  fputs(",\"rtol\":",b->jac_probe);vector_json(b->jac_probe,b->dassl->rtol,n);
  fputs(",\"atol\":",b->jac_probe);vector_json(b->jac_probe,b->dassl->atol,n);
  fprintf(b->jac_probe,",\"nominal_floor_active\":%s,\"floor_columns\":%ld,\"native_weights_unchanged\":%s,\"wt\":",
      b->nominal_floor?"true":"false",floor_columns,original_weights==fingerprint(wt,n)?"true":"false");
  vector_json(b->jac_probe,wt,n);fputs(",\"jacobian_wt\":",b->jac_probe);vector_json(b->jac_probe,jac_weights,n);
  fputs(",\"matrix\":",b->jac_probe);vector_json(b->jac_probe,pd,n*n);
  /* DDASKR IWORK (1-based) 7 K, 8 KOLD, 11 NST, 14 NETF, 15 NCFN; cumulative counters. */
  fprintf(b->jac_probe,",\"gate_time_s\":%.17g,\"ddaskr_k\":%d,\"ddaskr_kold\":%d,\"ddaskr_nst\":%d,\"ddaskr_netf\":%d,\"ddaskr_ncfn\":%d",
      b->jac_time_count?b->jac_times[b->jac_time_next]:-1.0,b->dassl->iwork[6],b->dassl->iwork[7],
      b->dassl->iwork[10],b->dassl->iwork[13],b->dassl->iwork[14]);
  fprintf(b->jac_probe,",\"observer_memory_unchanged\":%s}\n",
      matrix==fingerprint(pd,n*n)&&state==fingerprint(y,n)&&derivative==fingerprint(yp,n)?"true":"false");
  fflush(b->jac_probe);
  if (b->jac_time_count) b->jac_time_next++;
  if (b->jac_time_count?b->jac_time_next>=b->jac_time_count:b->jac_probe_calls>=3) {fclose(b->jac_probe);b->jac_probe=NULL;}
  return result;
}

static int perform(DATA *data,threadData_t *thread,void *solver) {
  Bridge *b=active;const char *path=getenv("CPS_NATIVE_JACOBIAN_PROBE");
  const char *floor=getenv("CPS_NATIVE_JAC_NOMINAL_FLOOR");
  if (floor && strcmp(floor,"1")) fail("unsupported nominal-floor profile");
  b->nominal_floor=floor && floor[0];
  if ((path && path[0]) || b->nominal_floor) {
    SOLVER_INFO *info=solver;
    if (info->solverMethod!=S_DASSL || !info->solverData) fail("Jacobian diagnostic requires initialized DASSL");
    b->dassl=info->solverData;
    if (b->dassl->N!=data->modelData->nStates || !b->dassl->jacobianFunction) fail("Jacobian diagnostic shape mismatch");
    if (path && path[0]) {b->jac_probe=fopen(path,"wx");if (!b->jac_probe) fail("fresh Jacobian diagnostic file required");}
    const char *times=getenv("CPS_NATIVE_JAC_TIMES");
    if (times && times[0]) {
      if (!b->jac_probe) fail("timed Jacobian capture requires the Jacobian diagnostic file");
      char *cursor=(char*)times,*end;
      while (*cursor) {
        if (b->jac_time_count>=8) fail("too many Jacobian capture times");
        double value=strtod(cursor,&end);
        if (end==cursor || !isfinite(value) || (b->jac_time_count && value<=b->jac_times[b->jac_time_count-1]))
          fail("Jacobian capture times must be finite and increasing");
        b->jac_times[b->jac_time_count++]=value;cursor=end;
        if (*cursor==',') cursor++; else if (*cursor) fail("malformed Jacobian capture times");
      }
    }
    if (b->nominal_floor) {
      if ((void*)b->dassl->jacobianFunction!=dlsym(RTLD_DEFAULT,"jacA_numColored")) fail("nominal floor requires original colored numerical Jacobian");
      b->shadow_weights=malloc(b->dassl->N*sizeof(double));
      if (!b->shadow_weights) fail("shadow weight allocation failed");
    }
    b->saved_jacobian=b->dassl->jacobianFunction;b->dassl->jacobianFunction=jacobian;
    fprintf(stderr,"CPS_INPUT_BRIDGE_JACOBIAN_DIAGNOSTIC states=%ld max_order=%u info_length=%u limit=%u\n",
        b->dassl->N,b->dassl->info[8]?(unsigned)b->dassl->iwork[2]:maxOrder,infoLength,b->jac_time_count?b->jac_time_count:3);
  }
  int result=b->original->performSimulation(data,thread,solver);
  if (b->dassl) b->dassl->jacobianFunction=b->saved_jacobian;
  return result;
}

static void capture(DATA *data, threadData_t *thread) {
  if (!active || active->data != data || !thread) fail("unexpected model/thread");
  if (active->thread && (!pthread_equal(active->solver_thread, pthread_self()) || active->thread != thread))
    fail("multiple solver threads are outside this adapter contract");
  active->thread = thread;
  active->solver_thread = pthread_self();
}

static int ode(DATA *data, threadData_t *thread) {
  capture(data, thread);
  int result=active->original->functionODE(data, thread);
  record_rhs(data);
  record_branch(data);
  return result;
}

static int dae(DATA *data, threadData_t *thread) {
  capture(data, thread);
  return active->original->functionDAE(data, thread);
}

void *omc_embedded_server_init(DATA *data, double t, double step, const char *argv0,
    void (*sync)(DATA*, double), int port) {
  if (active) fail("only one server instance supported");
  Bridge *b = calloc(1, sizeof(*b));
  if (!b) fail("allocation failed");
  b->data = data;
  b->library = dlopen("/usr/lib/x86_64-linux-gnu/omc/libomopcua.so", RTLD_NOW | RTLD_LOCAL);
  if (!b->library) fail(dlerror());
  b->init = dlsym(b->library, "omc_embedded_server_init");
  b->wait = dlsym(b->library, "omc_wait_for_step");
  b->deinit = dlsym(b->library, "omc_embedded_server_deinit");
  b->update = dlsym(b->library, "omc_embedded_server_update");
  if (!b->init || !b->wait || !b->deinit || !b->update) fail("upstream server API incomplete");
  b->original = data->callback;
  memcpy(&b->callbacks, b->original, sizeof(b->callbacks));
  if (!b->callbacks.functionODE || !b->callbacks.functionDAE || !b->callbacks.input_function)
    fail("generated callbacks incomplete");
  b->callbacks.functionODE = ode;
  b->callbacks.functionDAE = dae;
  b->callbacks.performSimulation = perform;
  active = b;
  data->callback = &b->callbacks;
  b->server = b->init(data, t, step, argv0, sync, port);
  if (!b->server) fail("upstream server initialization failed");
  /* The stock server starts its service thread before registering variables.
   * An open TCP port is therefore not a complete namespace readiness signal.
   */
  fprintf(stderr, "CPS_INPUT_BRIDGE_NAMESPACE_READY time=%.17g\n", t);
  fflush(stderr);
  const char *probe_path=getenv("CPS_NATIVE_ODE_PROBE");
  if (probe_path && probe_path[0]) {
    rhs_probe_calls=0;
    rhs_probe=fopen(probe_path,"wx");
    if (!rhs_probe) fail("fresh RHS diagnostic file required");
    fprintf(rhs_probe,"time,discrete,initial,context,old_context,sample_activated");
    for (long i=0;i<data->modelData->nInputVars;i++) fprintf(rhs_probe,",input%ld",i);
    for (long i=0;i<data->modelData->nStates;i++) fprintf(rhs_probe,",x%ld",i);
    for (long i=0;i<data->modelData->nStates;i++) fprintf(rhs_probe,",dx%ld",i);
    fputc('\n',rhs_probe);
    fprintf(stderr,"CPS_INPUT_BRIDGE_RHS_DIAGNOSTIC states=%ld inputs=%ld limit=1000\n",
        data->modelData->nStates,data->modelData->nInputVars);
  }
  const char *branch_path=getenv("CPS_NATIVE_BRANCH_COUNTER");
  if (branch_path && branch_path[0]) open_branch_counter(data,branch_path);
  return b;
}

void omc_wait_for_step(void *handle) {
  Bridge *b = handle;
  b->wait(b->server);
}

int omc_embedded_server_update(void *handle, double t, int *terminate) {
  Bridge *b = handle;
  int changed = b->update(b->server, t, terminate);
  if (changed && !*terminate) {
    if (!b->thread || !pthread_equal(b->solver_thread, pthread_self()))
      fail("input application requires a preceding safe solver step");
    /* The upstream server has copied inputVars. Apply generated inputs and
     * iterate events BEFORE perform_simulation stores the new pre-values.
     * updateDiscreteSystem begins with functionDAE; it does not overwrite
     * input pre-values before this first event evaluation (1.27.1).
     */
    b->original->input_function(b->data, b->thread);
    updateDiscreteSystem(b->data, b->thread);
    saveZeroCrossingsAfterEvent(b->data, b->thread);
    fprintf(stderr, "CPS_INPUT_BRIDGE_APPLIED time=%.17g\n", t);
    fflush(stderr);
  }
  return changed; /* Native caller restarts its integrator and stores history. */
}

void omc_embedded_server_deinit(void *handle) {
  Bridge *b = handle;
  b->deinit(b->server);
  b->data->callback = b->original;
  active = NULL;
  if (rhs_probe) {fclose(rhs_probe);rhs_probe=NULL;}
  if (branch_out) {
    branch_emit(1);fclose(branch_out);fclose(branch_retries);
    branch_out=branch_retries=NULL;free(branch_windows);branch_windows=NULL;
  }
  if (b->jac_probe) fclose(b->jac_probe);
  free(b->shadow_weights);
  dlclose(b->library);
  free(b);
}
