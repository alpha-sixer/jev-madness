"""Ephemeral progress, scoped to the random ID of one active browser request."""
import re
from flask import request, abort

_active = {}


def install(app):
    @app.before_request
    def begin_draw():
        if request.endpoint != 'search':
            return
        ticket = request.headers.get('X-Draw')
        if ticket:
            if not re.fullmatch('[a-f0-9]{32}', ticket) or ticket in _active:
                abort(400)
            request.environ['draw'] = ticket
            progress('upload')

    @app.teardown_request
    def finish_draw(error):
        _active.pop(request.environ.get('draw'), None)

    @app.get('/progress')
    def current_draw():
        state = _active.get(request.headers.get('X-Draw'), {})
        return state, 200, {'Cache-Control': 'no-store'}


def progress(stage, **details):
    if request.environ.get('draw'):
        _active[request.environ['draw']] = dict(stage=stage, **details)


def judging(boxes, order):
    progress('judging', count=len(boxes), preview=[[i+1, boxes[i]] for i in order[:4]])


def result(boxes, order, response, seconds, dense=False):
    from solver import rank, consensus
    answers = response['answers']
    target = answers['target']['noul']
    ranked = rank(boxes, order, answers)
    if dense:
        ranked = consensus(ranked)
    games = [answers[f'q{i}']['probabilities'] for i in range((len(order)+1)//2)]
    return dict(top=ranked[:16 if dense else 3] if target>.5 else [], dense=dense, target=target, count=len(boxes),
                seconds=seconds, tokens=response['usage']['input_tokens'], boxes=boxes,
                order=order, neither=[p.get('neither', 0) for p in games],
                scores=[p[side] for p in games for side in ('left','right') if side in p][:len(order)])
