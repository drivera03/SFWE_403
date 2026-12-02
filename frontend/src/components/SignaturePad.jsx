import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef } from 'react';

const HEIGHT = 160;

// Drawn customer signature for checkout. Works with mouse, touch, and stylus
// through Pointer Events. Calls onChange with a PNG data URL after each stroke,
// or null when cleared. The parent can call ref.current.clear() to reset it.
const SignaturePad = forwardRef(function SignaturePad({ onChange, disabled = false }, ref) {
  const canvasRef = useRef(null);
  const drawingRef = useRef(false);
  const hasInkRef = useRef(false);

  // Fills the canvas white so the saved PNG prints cleanly (no transparent background).
  const resetCanvas = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ratio = window.devicePixelRatio || 1;
    const width = canvas.offsetWidth;
    canvas.width = width * ratio;
    canvas.height = HEIGHT * ratio;
    const ctx = canvas.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, width, HEIGHT);
    ctx.lineWidth = 2.2;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.strokeStyle = '#0f172a';
    hasInkRef.current = false;
  }, []);

  const clear = useCallback(() => {
    resetCanvas();
    onChange?.(null);
  }, [resetCanvas, onChange]);

  useImperativeHandle(ref, () => ({ clear }), [clear]);

  useEffect(() => {
    resetCanvas();
  }, [resetCanvas]);

  const pointFor = (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  };

  const handlePointerDown = (e) => {
    if (disabled) return;
    e.preventDefault();
    canvasRef.current.setPointerCapture(e.pointerId);
    drawingRef.current = true;
    const ctx = canvasRef.current.getContext('2d');
    const { x, y } = pointFor(e);
    ctx.beginPath();
    ctx.moveTo(x, y);
    // A dot, so a single tap still leaves a mark.
    ctx.lineTo(x + 0.01, y + 0.01);
    ctx.stroke();
    hasInkRef.current = true;
  };

  const handlePointerMove = (e) => {
    if (!drawingRef.current) return;
    const ctx = canvasRef.current.getContext('2d');
    const { x, y } = pointFor(e);
    ctx.lineTo(x, y);
    ctx.stroke();
  };

  const handlePointerUp = () => {
    if (!drawingRef.current) return;
    drawingRef.current = false;
    if (hasInkRef.current) onChange?.(canvasRef.current.toDataURL('image/png'));
  };

  return (
    <div>
      <canvas
        ref={canvasRef}
        aria-label="Customer signature pad"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        style={{
          display: 'block',
          width: '100%',
          height: `${HEIGHT}px`,
          border: '1px dashed #94a3b8',
          borderRadius: '6px',
          background: '#fff',
          touchAction: 'none',
          cursor: disabled ? 'not-allowed' : 'crosshair',
        }}
      />
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '4px' }}>
        <span style={{ fontSize: '0.75rem', color: '#64748b' }}>Sign above with mouse, finger, or stylus</span>
        <button
          type="button"
          onClick={clear}
          disabled={disabled}
          style={{ background: 'none', border: 'none', color: '#0284c7', fontSize: '0.8rem', cursor: 'pointer', fontWeight: 600 }}
        >
          Clear
        </button>
      </div>
    </div>
  );
});

export default SignaturePad;
