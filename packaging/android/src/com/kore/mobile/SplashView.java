package com.kore.mobile;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.view.View;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.LinearInterpolator;

public class SplashView extends View {
    private static final int BG = Color.rgb(15, 17, 21);

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint barPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF rect = new RectF();
    private Bitmap logo;
    private ValueAnimator phaseAnimator;
    private ValueAnimator introAnimator;
    private float phase = 0f;
    private float intro = 0f;
    private float density = 1f;
    private float centerX = 0f;
    private float centerY = 0f;
    private Shader glowShader;
    private Shader shimmerShader;
    private float shimmerSegment = 0f;

    public SplashView(Context context) {
        super(context);
        density = context.getResources().getDisplayMetrics().density;
        setBackgroundColor(BG);
        try {
            logo = BitmapFactory.decodeResource(getResources(), R.mipmap.ic_launcher_fg);
        } catch (Throwable ignored) {
            logo = null;
        }
    }

    private float dp(float value) {
        return value * density;
    }

    private float sp(float value) {
        return value * getResources().getDisplayMetrics().scaledDensity;
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        super.onSizeChanged(w, h, oldw, oldh);
        centerX = w / 2f;
        centerY = h / 2f - dp(18f);
        glowShader = new RadialGradient(
                centerX,
                centerY,
                dp(260f),
                new int[] {
                        Color.argb(66, 91, 231, 242),
                        Color.argb(40, 91, 76, 240),
                        0x000F1115
                },
                new float[] {0f, 0.45f, 1f},
                Shader.TileMode.CLAMP);
        shimmerSegment = dp(138f) * 0.34f;
        shimmerShader = new LinearGradient(
                0f, 0f, shimmerSegment, 0f,
                new int[] {
                        Color.argb(0, 91, 231, 242),
                        Color.argb(255, 91, 231, 242),
                        Color.argb(255, 120, 110, 255),
                        Color.argb(0, 120, 110, 255)
                },
                null,
                Shader.TileMode.CLAMP);
    }

    @Override
    protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        if (getVisibility() == VISIBLE) {
            startAnimators();
        }
    }

    @Override
    protected void onDetachedFromWindow() {
        stopAnimators();
        super.onDetachedFromWindow();
    }

    @Override
    protected void onVisibilityChanged(View changedView, int visibility) {
        super.onVisibilityChanged(changedView, visibility);
        if (visibility == VISIBLE && isAttachedToWindow()) {
            startAnimators();
        } else if (visibility != VISIBLE) {
            stopAnimators();
        }
    }

    private void startAnimators() {
        if (phaseAnimator == null) {
            phaseAnimator = ValueAnimator.ofFloat(0f, 1f);
            phaseAnimator.setDuration(2400L);
            phaseAnimator.setRepeatCount(ValueAnimator.INFINITE);
            phaseAnimator.setInterpolator(new LinearInterpolator());
            phaseAnimator.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                @Override
                public void onAnimationUpdate(ValueAnimator animation) {
                    phase = (Float) animation.getAnimatedValue();
                    invalidate();
                }
            });
        }
        if (!phaseAnimator.isStarted()) {
            phaseAnimator.start();
        }
        if (intro < 1f) {
            if (introAnimator == null) {
                introAnimator = ValueAnimator.ofFloat(0f, 1f);
                introAnimator.setDuration(780L);
                introAnimator.setInterpolator(new DecelerateInterpolator());
                introAnimator.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                    @Override
                    public void onAnimationUpdate(ValueAnimator animation) {
                        intro = (Float) animation.getAnimatedValue();
                        invalidate();
                    }
                });
            }
            if (!introAnimator.isStarted()) {
                introAnimator.start();
            }
        }
    }

    private void stopAnimators() {
        if (phaseAnimator != null) {
            phaseAnimator.cancel();
        }
        if (introAnimator != null) {
            introAnimator.cancel();
        }
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        float width = getWidth();
        float height = getHeight();
        if (width <= 0f || height <= 0f) {
            return;
        }
        float cx = centerX > 0f ? centerX : width / 2f;
        float cy = centerY != 0f ? centerY : height / 2f - dp(18f);
        float wave = (float) Math.sin(phase * Math.PI * 2f);
        float pulse = 0.5f + 0.5f * wave;

        canvas.drawColor(BG);

        if (glowShader != null) {
            glowPaint.setShader(glowShader);
            glowPaint.setAlpha((int) (170f + 85f * pulse));
            canvas.drawCircle(cx, cy, dp(260f), glowPaint);
            glowPaint.setShader(null);
            glowPaint.setAlpha(255);
        }

        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(dp(1f));
        paint.setColor(Color.argb(28, 235, 240, 250));
        canvas.drawCircle(cx, cy, dp(76f), paint);
        canvas.drawCircle(cx, cy, dp(92f), paint);

        float angle = phase * 360f;
        for (int i = 0; i < 10; i++) {
            float start = angle - i * 6f - 10f;
            int alpha = (int) (200f * (1f - i / 10f));
            paint.setStrokeWidth(dp(2.4f));
            paint.setColor(Color.argb(alpha, 91, 231, 242));
            rect.set(cx - dp(76f), cy - dp(76f), cx + dp(76f), cy + dp(76f));
            canvas.drawArc(rect, start, 10f, false, paint);
        }
        for (int i = 0; i < 7; i++) {
            float start = 140f - angle * 0.72f - i * 5f;
            int alpha = (int) (120f * (1f - i / 7f));
            paint.setStrokeWidth(dp(1.8f));
            paint.setColor(Color.argb(alpha, 120, 110, 255));
            rect.set(cx - dp(92f), cy - dp(92f), cx + dp(92f), cy + dp(92f));
            canvas.drawArc(rect, start, 8f, false, paint);
        }

        float breath = 1f + 0.022f * wave;
        float floatY = (float) Math.sin(phase * Math.PI * 2f + 0.6f) * dp(2.5f);
        float scale = (0.82f + 0.18f * intro) * breath;
        float logoSize = dp(176f) * scale;
        paint.setStyle(Paint.Style.FILL);
        if (logo != null) {
            paint.setAlpha((int) (255f * Math.min(1f, intro * 1.25f)));
            rect.set(
                    cx - logoSize / 2f,
                    cy - logoSize / 2f + floatY,
                    cx + logoSize / 2f,
                    cy + logoSize / 2f + floatY);
            canvas.drawBitmap(logo, null, rect, paint);
            paint.setAlpha(255);
        } else {
            float tile = dp(104f) * scale;
            rect.set(cx - tile / 2f, cy - tile / 2f + floatY, cx + tile / 2f, cy + tile / 2f + floatY);
            paint.setShader(new LinearGradient(
                    rect.left, rect.top, rect.right, rect.bottom,
                    Color.rgb(28, 31, 39), Color.rgb(10, 12, 16), Shader.TileMode.CLAMP));
            canvas.drawRoundRect(rect, dp(26f), dp(26f), paint);
            paint.setShader(null);
            textPaint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
            textPaint.setTextSize(dp(52f) * scale);
            textPaint.setColor(Color.rgb(240, 250, 252));
            textPaint.setAlpha((int) (255f * Math.min(1f, intro * 1.25f)));
            textPaint.setTextAlign(Paint.Align.CENTER);
            float baseline = cy - (textPaint.ascent() + textPaint.descent()) / 2f + floatY;
            canvas.drawText("Z", cx, baseline, textPaint);
            textPaint.setTextAlign(Paint.Align.LEFT);
        }

        float brandAlpha = Math.max(0f, Math.min(1f, (intro - 0.30f) / 0.70f));
        if (brandAlpha > 0f) {
            textPaint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
            textPaint.setTextSize(sp(27f));
            textPaint.setColor(Color.rgb(242, 246, 252));
            textPaint.setAlpha((int) (255f * brandAlpha));
            drawSpacedCentered(canvas, "ZenCode", cx, cy + dp(136f), dp(1.0f));

            float barWidth = dp(138f);
            float barHeight = dp(3f);
            float left = cx - barWidth / 2f;
            float top = cy + dp(160f);
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(Color.argb((int) (40f * brandAlpha), 235, 240, 250));
            rect.set(left, top, left + barWidth, top + barHeight);
            canvas.drawRoundRect(rect, barHeight / 2f, barHeight / 2f, paint);

            float segment = shimmerSegment > 0f ? shimmerSegment : barWidth * 0.34f;
            float x = left - segment + (barWidth + segment * 2f) * phase;
            int alpha = (int) (255f * brandAlpha);
            canvas.save();
            canvas.clipRect(left, top, left + barWidth, top + barHeight);
            canvas.translate(x, 0f);
            if (shimmerShader != null) {
                barPaint.setShader(shimmerShader);
            } else {
                barPaint.setShader(new LinearGradient(
                        0f, 0f, segment, 0f,
                        new int[] {
                                Color.argb(0, 91, 231, 242),
                                Color.argb(255, 91, 231, 242),
                                Color.argb(255, 120, 110, 255),
                                Color.argb(0, 120, 110, 255)
                        },
                        null,
                        Shader.TileMode.CLAMP));
            }
            barPaint.setAlpha(alpha);
            rect.set(0f, top, segment, top + barHeight);
            canvas.drawRoundRect(rect, barHeight / 2f, barHeight / 2f, barPaint);
            canvas.restore();
            barPaint.setShader(null);
            barPaint.setAlpha(255);
        }
    }

    private void drawSpacedCentered(Canvas canvas, String text, float cx, float baseline, float spacing) {
        float total = 0f;
        int count = text.length();
        for (int i = 0; i < count; i++) {
            total += textPaint.measureText(text, i, i + 1);
            if (i < count - 1) {
                total += spacing;
            }
        }
        float x = cx - total / 2f;
        for (int i = 0; i < count; i++) {
            canvas.drawText(text, i, i + 1, x, baseline, textPaint);
            x += textPaint.measureText(text, i, i + 1) + spacing;
        }
    }
}
