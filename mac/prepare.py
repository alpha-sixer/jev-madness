import sys,ctypes,resource,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import solver
import cv2 as cv
import numpy as np
import numpy.ma
cv.setNumThreads(1)
cv.ocl.setUseOpenCL(False)
resource.setrlimit(resource.RLIMIT_CPU,(15,16))
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
err=ctypes.c_char_p()
lib=ctypes.CDLL('/usr/lib/libsandbox.dylib')
if lib.sandbox_init(b'(version 1)(deny default)(allow sysctl-read)',0,ctypes.byref(err)):
    sys.exit(1)

# The key and usage counter stay in the parent. Only the two images enter here.
def decode(data):
    if not data.startswith((b'\xff\xd8\xff',b'\x89PNG\r\n\x1a\n')):
        raise ValueError()
    image = cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_COLOR)
    if image is None or max(image.shape[:2]) > 4096:
        raise ValueError()
    return image

try:
    raw = sys.stdin.buffer.read()
    size = int(sys.argv[1])
    ref, board = raw[:size],raw[size:]
    ref = decode(ref)
    image = decode(board)
    boxes, dense = solver.extract(image, ref.shape)
    if not boxes:
        print('[]')
    else:
        order,payload = solver.build(image,boxes,ref,dense)
        print(json.dumps([boxes,order,payload,dense],separators=(',',':')))
except (ValueError,cv.error):
    sys.exit(2)
