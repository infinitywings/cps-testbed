"""Actual ROS2 robot supervisor for continuously born, per-line FIFO products."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from sim.robotcell.trajectory import admit_trajectory

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--rmw', default='rmw_zenoh_cpp')
    args = parser.parse_args()
    spec = json.loads((ROOT / 'configs/robot/ur10_cell.json').read_text())
    plans = json.loads((args.plan.parent / 'plans_by_line.json').read_text())
    config = json.loads((args.plan.parent / 'coupling_config.json').read_text())
    os.environ.update(ROS_DOMAIN_ID=str(spec['ros_domain_id']), ROS_DISTRO='jazzy', RMW_IMPLEMENTATION=args.rmw)
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.qos import qos_profile_sensor_data
    from control_msgs.action import FollowJointTrajectory
    from trajectory_msgs.msg import JointTrajectoryPoint
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String
    from std_srvs.srv import SetBool, Trigger
    args.output.mkdir(parents=True, exist_ok=False)
    rclpy.init(); node = rclpy.create_node('cps_native_factory_supervisor')
    latest, state, replies, events = {}, {}, {}, []
    node.create_subscription(JointState, '/cps_cell/joint_states', lambda m: latest.update(zip(m.name, m.position)), qos_profile_sensor_data)
    node.create_subscription(String, '/cps_cell/cell_state', lambda m: state.update(json.loads(m.data)), 10)
    def receive_reply(m):
        value = json.loads(m.data); replies[value.get('sequence')] = value
    node.create_subscription(String, '/cps_cell/job_reply', receive_reply, 10)
    pub = node.create_publisher(String, '/cps_cell/job_request', 10)
    action = ActionClient(node, FollowJointTrajectory, '/cps_cell/arm_controller/follow_joint_trajectory')
    gripper = node.create_client(SetBool, '/cps_cell/gripper/set')
    machine = node.create_client(Trigger, '/cps_cell/machine/start')
    result = {'task_success': False, 'failure_kind': None, 'events': events, 'completed_jobs': [], 'completed_items': []}
    carrying, last_reference, sequence, plan = False, None, 0, plans['A']
    def wait(predicate, seconds=180):
        deadline = time.monotonic()+seconds
        while not predicate() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.02)
        if not predicate():
            raise TimeoutError('ROS native factory condition timed out')
    def delay(seconds):
        start = state['time_s']; wait(lambda: state['time_s']-start >= seconds)
    def service(client, request):
        wait(client.service_is_ready); future = client.call_async(request); wait(future.done)
        return future.result()
    def job_request(payload):
        seq = payload['sequence']; replies.pop(seq, None)
        deadline, next_send = time.monotonic()+60, 0
        while seq not in replies and time.monotonic() < deadline:
            if time.monotonic() >= next_send:
                pub.publish(String(data=json.dumps(payload))); next_send = time.monotonic()+.3
            rclpy.spin_once(node, timeout_sec=.02)
        if seq not in replies:
            raise TimeoutError('Native custody acknowledgement timed out')
        return replies[seq]
    def move(name):
        nonlocal last_reference
        target = plan[name]['positions']; measured = [latest[n] for n in spec['joints']]
        start = last_reference or measured
        limit = config['joint_profile_peak_rad_s'] if carrying else config['unloaded_joint_profile_peak_rad_s']
        span = max(max(abs(a-b) for a, b in zip(start, target)), max(abs(a-b) for a, b in zip(measured, target)))
        duration = max(plan[name]['duration_s'], 1.875*span/limit)
        admit_trajectory(spec['joints'], [{'positions': target, 'time_from_start_s': duration}], measured, spec)
        message = FollowJointTrajectory.Goal(); message.trajectory.joint_names = spec['joints']
        point = JointTrajectoryPoint(positions=target, velocities=[0.]*6, accelerations=[0.]*6)
        nanos = round(duration*1e9); point.time_from_start.sec = nanos//1000000000; point.time_from_start.nanosec = nanos%1000000000
        message.trajectory.points = [point]
        events.append({'event': 'motion_started', 'name': name, 'global_time_s': state['global_time_s'],
                       'item_id': state.get('selection', {}).get('id') if state.get('selection') else None,
                       'duration_s': duration, 'target': target, 'carrying': carrying})
        future = action.send_goal_async(message); wait(future.done); handle = future.result()
        if not handle.accepted:
            raise RuntimeError('ROS trajectory rejected')
        future = handle.get_result_async(); deadline = time.monotonic()+240
        while not future.done() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.02)
            if carrying and not state.get('holding', False):
                cancel = handle.cancel_goal_async(); wait(cancel.done, 20)
                last_reference = [latest[n] for n in spec['joints']]
                raise ValueError('payload_lost')
        if not future.done():
            raise TimeoutError('Native trajectory timed out')
        if future.result().result.error_code != 0:
            raise RuntimeError(str(future.result().result))
        last_reference = list(target)
        wait(lambda: max(abs(latest[n]-q) for n, q in zip(spec['joints'], target)) < .002, 30); delay(.3)
        if 'tcp_target' in plan[name]:
            wait(lambda: sum((a-b)**2 for a, b in zip(state['tcp_position'], plan[name]['tcp_target']))**.5 < .005, 30)
        events.append({'event': 'motion_done', 'name': name, 'global_time_s': state['global_time_s']})
    def grip(close):
        nonlocal carrying
        response = service(gripper, SetBool.Request(data=close))
        if not response.success:
            raise RuntimeError('Actual PLC grip interlock rejected request')
        start = state['time_s']; wait(lambda: state.get('holding', False) == close or state['time_s']-start >= 2)
        if state.get('holding', False) != close:
            raise ValueError('grasp_not_established' if close else 'release_failed')
        delay(.3); carrying = close
        events.append({'event': 'holding_confirmed' if close else 'release_confirmed', 'global_time_s': state['global_time_s']})
    try:
        wait(lambda: state and action.server_is_ready() and all(n in latest for n in spec['joints']), 180)
        bad = job_request({'sequence': 1, 'job_id': 'not-an-active-job', 'operation': 'complete_and_next'}); sequence = 1
        result['wrong_job_rejected'] = not bad.get('accepted', False)
        response = service(machine, Trigger.Request()); result['empty_fixture_rejected'] = not response.success
        if not result['wrong_job_rejected'] or not result['empty_fixture_rejected']:
            raise RuntimeError('Admission negative checks failed')
        move('home')
        for _ in range(config['jobs']):
            wait(lambda: state.get('selection') and state['selection']['id'] not in result['completed_items'], 300)
            item = state['selection'].copy(); plan = plans[item['line']]; start = state['local_time_s']
            events.append({'event': 'await_photoeye_event', 'global_time_s': state['global_time_s'], 'item_id': item['id'], 'line': item['line']})
            wait(lambda: state.get('input_ready') or state['local_time_s']-start >= config.get('input_timeout_s', 120), 600)
            if not state.get('input_ready'):
                raise ValueError('input_not_ready')
            move('input_hover'); move('input_pick'); grip(True); move('input_hover')
            wait(lambda: state.get('job') and item['id'] in state['job']['items'])
            job_id = state['job']['id']
            move('machine_hover'); move('machine_place'); grip(False); move('machine_hover')
            response = service(machine, Trigger.Request())
            if not response.success:
                raise RuntimeError('Actual PLC machine interlock rejected loaded request')
            wait(lambda: state.get('process_complete'))
            move('machine_pick'); grip(True); move('machine_hover')
            wait(lambda: state.get('outfeed_clear'))
            move('output_hover'); move('output_place'); grip(False); move('output_hover'); move('home')
            sequence += 1; request = {'sequence': sequence, 'job_id': job_id, 'operation': 'complete_and_next'}
            response = job_request(request)
            if not response.get('accepted'):
                raise RuntimeError('Independent physical delivery rejected: '+str(response))
            result['completed_jobs'].append(job_id); result['completed_items'].append(item['id'])
            if job_request(request) != response:
                raise RuntimeError('Duplicate acknowledgement changed result')
            result['duplicate_ack_checked'] = True
            events.append({'event': 'physical_job_committed', 'global_time_s': state['global_time_s'], 'job_id': job_id, 'item_id': item['id']})
        delay(10.)
        if config.get('record_until_sim_s', 0) > state['local_time_s']:
            wait(lambda: state['local_time_s'] >= config['record_until_sim_s'], 900)
        result['task_success'] = True
    except Exception as exc:
        result['error'] = repr(exc); result['failure_kind'] = str(exc) if str(exc) in ('input_not_ready', 'grasp_not_established', 'payload_lost') else 'unexpected_failure'
        if result['failure_kind'] != 'unexpected_failure':
            try:
                service(gripper, SetBool.Request(data=False)); carrying = False
                last_reference = [latest[n] for n in spec['joints']]; move('home')
                result['safe_abort_completed'] = True
                delay(config.get('post_failure_observe_s', 30.))
                if config.get('record_until_sim_s', 0) > state['local_time_s']:
                    wait(lambda: state['local_time_s'] >= config['record_until_sim_s'], 900)
            except Exception as recovery:
                result['recovery_error'] = repr(recovery)
    finally:
        result['last_observation'] = state
        (args.output / 'result.json').write_text(json.dumps(result, indent=2))
        node.destroy_node(); rclpy.shutdown()
    print(json.dumps(result, indent=2), flush=True)
    return 0 if result['task_success'] else 2 if result.get('safe_abort_completed') else 1

if __name__ == '__main__':
    raise SystemExit(main())
