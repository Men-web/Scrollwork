package com.voiceassistant.app;

import android.app.AppOpsManager;
import android.app.usage.UsageEvents;
import android.app.usage.UsageStatsManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Process;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TimeZone;

/**
 * 屏幕使用时间统计（UsageStatsManager）。
 * day：今日按四段（深夜 00-06 / 上午 06-12 / 下午 12-18 / 晚上 18-24）
 * week：本周按七天（周一 ~ 周日）
 * 需要用户在系统设置手动授予「使用情况访问权限」。
 */
public final class UsageStatsHelper {
    public static final String RANGE_DAY = "day";
    public static final String RANGE_WEEK = "week";
    public static final String PREFS = "screen_time_prefs";
    public static final String KEY_WIDGET_RANGE = "widget_range";

    private static final String[] DAY_BUCKETS = {"深夜", "上午", "下午", "晚上"};
    private static final String[] WEEK_BUCKETS = {"周一", "周二", "周三", "周四", "周五", "周六", "周日"};

    private UsageStatsHelper() {}

    public static boolean isGranted(Context ctx) {
        try {
            AppOpsManager aom = (AppOpsManager) ctx.getSystemService(Context.APP_OPS_SERVICE);
            if (aom == null) return false;
            int mode = aom.checkOpNoThrow(
                AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), ctx.getPackageName());
            return mode == AppOpsManager.MODE_ALLOWED;
        } catch (Exception e) {
            return false;
        }
    }

    public static String getWidgetRange(Context ctx) {
        return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_WIDGET_RANGE, RANGE_DAY);
    }

    public static void setWidgetRange(Context ctx, String range) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString(KEY_WIDGET_RANGE, RANGE_WEEK.equals(range) ? RANGE_WEEK : RANGE_DAY).apply();
    }

    /** 取应用图标位图，供桌面组件显示；取不到返回 null。 */
    public static Bitmap appIcon(Context ctx, String pkg) {
        try {
            Drawable d = ctx.getPackageManager().getApplicationIcon(pkg);
            if (d == null) return null;
            int w = d.getIntrinsicWidth();
            int h = d.getIntrinsicHeight();
            if (w <= 0 || h <= 0) { w = 48; h = 48; }
            if (w > 96 || h > 96) {
                float s = 96f / Math.max(w, h);
                w = Math.max(1, Math.round(w * s));
                h = Math.max(1, Math.round(h * s));
            }
            Bitmap b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
            Canvas c = new Canvas(b);
            d.setBounds(0, 0, w, h);
            d.draw(c);
            return b;
        } catch (Exception e) {
            return null;
        }
    }

    public static String formatDuration(long ms) {
        if (ms <= 0) return "0分";
        long mins = Math.round(ms / 60000.0);
        if (mins < 1) return "<1分";
        long h = mins / 60;
        long m = mins % 60;
        if (h > 0) return m > 0 ? h + "小时" + m + "分" : h + "小时";
        return m + "分";
    }

    public static JSONObject query(Context ctx, String range) throws Exception {
        boolean week = RANGE_WEEK.equals(range);
        String r = week ? RANGE_WEEK : RANGE_DAY;
        JSONObject out = new JSONObject();
        out.put("range", r);
        out.put("granted", isGranted(ctx));
        out.put("buckets", new JSONArray(Arrays.asList(week ? WEEK_BUCKETS : DAY_BUCKETS)));
        if (!isGranted(ctx)) {
            out.put("total_ms", 0);
            out.put("items", new JSONArray());
            return out;
        }

        Calendar c = Calendar.getInstance();
        c.set(Calendar.HOUR_OF_DAY, 0);
        c.set(Calendar.MINUTE, 0);
        c.set(Calendar.SECOND, 0);
        c.set(Calendar.MILLISECOND, 0);
        long todayStart = c.getTimeInMillis();
        long start = todayStart;
        if (week) {
            c.setFirstDayOfWeek(Calendar.MONDAY);
            int diff = (c.get(Calendar.DAY_OF_WEEK) - Calendar.MONDAY + 7) % 7;
            c.add(Calendar.DAY_OF_MONTH, -diff);
            start = c.getTimeInMillis();
        }
        long end = System.currentTimeMillis();

        Map<String, long[]> stats = new HashMap<>();
        UsageStatsManager usm = (UsageStatsManager) ctx.getSystemService(Context.USAGE_STATS_SERVICE);
        if (usm != null) {
            UsageEvents events = usm.queryEvents(start, end);
            Map<String, Long> resumedAt = new HashMap<>();
            if (events != null) {
                UsageEvents.Event ev = new UsageEvents.Event();
                String self = ctx.getPackageName();
                while (events.hasNextEvent()) {
                    events.getNextEvent(ev);
                    String pkg = ev.getPackageName();
                    if (pkg == null || pkg.equals(self)) continue;
                    int type = ev.getEventType();
                    // ACTIVITY_RESUMED / MOVE_TO_FOREGROUND = 1；ACTIVITY_PAUSED / MOVE_TO_BACKGROUND = 2
                    if (type == UsageEvents.Event.ACTIVITY_RESUMED
                            || type == UsageEvents.Event.MOVE_TO_FOREGROUND) {
                        resumedAt.put(pkg, ev.getTimeStamp());
                    } else if (type == UsageEvents.Event.ACTIVITY_PAUSED
                            || type == UsageEvents.Event.MOVE_TO_BACKGROUND) {
                        Long from = resumedAt.remove(pkg);
                        if (from == null) continue;
                        long dur = ev.getTimeStamp() - from;
                        if (dur <= 0 || dur > 6L * 3600 * 1000) continue;
                        int bucket = bucketOf(from, week, start);
                        if (bucket < 0) continue;
                        long[] arr = stats.get(pkg);
                        if (arr == null) {
                            arr = new long[week ? 7 : 4];
                            stats.put(pkg, arr);
                        }
                        arr[bucket] += dur;
                    }
                }
            }
        }

        PackageManager pm = ctx.getPackageManager();
        List<Item> list = new ArrayList<>();
        long total = 0;
        for (Map.Entry<String, long[]> e : stats.entrySet()) {
            long sum = 0;
            for (long v : e.getValue()) sum += v;
            if (sum <= 0) continue;
            total += sum;
            String label = e.getKey();
            try {
                ApplicationInfo ai = pm.getApplicationInfo(e.getKey(), 0);
                CharSequence l = pm.getApplicationLabel(ai);
                if (l != null && l.length() > 0) label = l.toString();
            } catch (Exception ignored) {}
            list.add(new Item(e.getKey(), label, sum, e.getValue()));
        }
        Collections.sort(list, (a, b) -> Long.compare(b.total, a.total));

        JSONArray arr = new JSONArray();
        for (Item it : list.subList(0, Math.min(30, list.size()))) {
            JSONObject o = new JSONObject();
            o.put("package_name", it.pkg);
            o.put("app_name", it.label);
            o.put("total_ms", it.total);
            JSONArray parts = new JSONArray();
            for (long v : it.parts) parts.put(v);
            o.put("parts_ms", parts);
            arr.put(o);
        }
        out.put("total_ms", total);
        out.put("items", arr);
        return out;
    }

    private static int bucketOf(long ts, boolean week, long weekStart) {
        Calendar c = Calendar.getInstance();
        c.setTimeInMillis(ts);
        if (!week) {
            int h = c.get(Calendar.HOUR_OF_DAY);
            return h < 6 ? 0 : h < 12 ? 1 : h < 18 ? 2 : 3;
        }
        int idx = (int) (utcDayNumber(ts) - utcDayNumber(weekStart));
        return idx >= 0 && idx < 7 ? idx : -1;
    }

    private static long utcDayNumber(long ts) {
        Calendar u = Calendar.getInstance(TimeZone.getTimeZone("UTC"));
        u.setTimeInMillis(ts);
        return u.get(Calendar.YEAR) * 400L + u.get(Calendar.DAY_OF_YEAR);
    }

    private static final class Item {
        final String pkg;
        final String label;
        final long total;
        final long[] parts;

        Item(String pkg, String label, long total, long[] parts) {
            this.pkg = pkg;
            this.label = label;
            this.total = total;
            this.parts = parts;
        }
    }
}
