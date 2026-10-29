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
#include "openmodelica_func.h"
#include "simulation/solver/model_help.h"
#include "simulation/solver/events.h"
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
} Bridge;

static Bridge *active = NULL;
static FILE *rhs_probe = NULL;
static unsigned rhs_probe_calls = 0;

static void record_rhs(DATA *data) {
  if (!rhs_probe) return;
  fprintf(rhs_probe,"%.17g,%d,%d",data->localData[0]->timeValue,
      data->simulationInfo->discreteCall,data->simulationInfo->initial);
  for (long i=0;i<data->modelData->nInputVars;i++) fprintf(rhs_probe,",%.17g",data->simulationInfo->inputVars[i]);
  for (long i=0;i<2*data->modelData->nStates;i++) fprintf(rhs_probe,",%.17g",data->localData[0]->realVars[i]);
  fputc('\n',rhs_probe);
  if (++rhs_probe_calls>=1000) {fclose(rhs_probe);rhs_probe=NULL;}
}

static void fail(const char *message) {
  fprintf(stderr, "CPS_INPUT_BRIDGE_FATAL %s\n", message);
  abort();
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
    fprintf(rhs_probe,"time,discrete,initial");
    for (long i=0;i<data->modelData->nInputVars;i++) fprintf(rhs_probe,",input%ld",i);
    for (long i=0;i<data->modelData->nStates;i++) fprintf(rhs_probe,",x%ld",i);
    for (long i=0;i<data->modelData->nStates;i++) fprintf(rhs_probe,",dx%ld",i);
    fputc('\n',rhs_probe);
    fprintf(stderr,"CPS_INPUT_BRIDGE_RHS_DIAGNOSTIC states=%ld inputs=%ld limit=1000\n",
        data->modelData->nStates,data->modelData->nInputVars);
  }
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
  dlclose(b->library);
  free(b);
}
