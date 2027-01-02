package com.voiceassistant.app;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.provider.Settings;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONObject;

/** 4x2 桌面组件：今日/本周屏幕时间 Top 3，点一下即刷新。 */
public class ScreenTimeWidgetProvider extends AppWidgetProvider {
    public static final String ACTION_REFRESH = "com.voiceassistant.app.SCREEN_TIME_REFRESH";

    private static final int[] ROW_IDS = {R.id.st_row1, R.id.st_row2, R.id.st_row3};
    private static final int[] NAME_IDS = {R.id.st_name1, R.id.st_name2, R.id.st_name3};
    private static final int[] DUR_IDS = {R.id.st_dur1, R.id.st_dur2, R.id.st_dur3};
    private static final int[] BAR_IDS = {R.id.st_bar1, R.id.st_bar2, R.id.st_bar3};

    @Override
    public void onUpdate(Context context, AppWidgetManager appWidgetManager, int[] appWidgetIds) {
        refreshAll(context);
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        if (ACTION_REFRESH.equals(intent.getAction())) {
            refreshAll(context);
            return;
        }
        super.onReceive(context, intent);
    }

    public static void refreshAll(Context context) {
        AppWidgetManager mgr = AppWidgetManager.getInstance(context);
        if (mgr == null) return;
        int[] ids = mgr.getAppWidgetIds(new ComponentName(context, ScreenTimeWidgetProvider.class));
        if (ids == null || ids.length == 0) return;
        for (int id : ids) updateOne(context, mgr, id);
    }

    private static void updateOne(Context context, AppWidgetManager mgr, int widgetId) {
        RemoteViews rv = new RemoteViews(context.getPackageName(), R.layout.screen_time_widget);
        String range = UsageStatsHelper.getWidgetRange(context);
        boolean week = UsageStatsHelper.RANGE_WEEK.equals(range);

        if (!UsageStatsHelper.isGranted(context)) {
            rv.setTextViewText(R.id.st_title, "屏幕使用时间");
            rv.setTextViewText(R.id.st_total, "待授权");
            rv.setTextViewText(R.id.st_legend, "点此开启「使用情况访问权限」");
            for (int i = 0; i < 3; i++) {
                rv.setViewVisibility(ROW_IDS[i], android.view.View.GONE);
            }
            Intent settings = new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS);
            settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;
            rv.setOnClickPendingIntent(R.id.st_root, PendingIntent.getActivity(context, 0, settings, flags));
            mgr.updateAppWidget(widgetId, rv);
            return;
        }

        try {
            JSONObject data = UsageStatsHelper.query(context, range);
            JSONArray buckets = data.getJSONArray("buckets");
            JSONArray items = data.getJSONArray("items");
            int count = buckets.length();
            rv.setTextViewText(R.id.st_title, week ? "本周屏幕时间" : "今日屏幕时间");
            rv.setTextViewText(R.id.st_total, UsageStatsHelper.formatDuration(data.optLong("total_ms")));
            rv.setTextViewText(R.id.st_legend, week
                ? "周一 周二 周三 周四 周五 周六 周日"
                : "深夜 · 上午 · 下午 · 晚上（点组件刷新）");

            for (int i = 0; i < 3; i++) {
                if (i >= items.length()) {
                    rv.setViewVisibility(ROW_IDS[i], android.view.View.GONE);
                    continue;
                }
                JSONObject it = items.getJSONObject(i);
                JSONArray parts = it.getJSONArray("parts_ms");
                long[] vals = new long[count];
                for (int j = 0; j < count; j++) vals[j] = parts.optLong(j);
                rv.setViewVisibility(ROW_IDS[i], android.view.View.VISIBLE);
                rv.setTextViewText(NAME_IDS[i], it.optString("app_name", "未知应用"));
                rv.setTextViewText(DUR_IDS[i], UsageStatsHelper.formatDuration(it.optLong("total_ms")));
                rv.setTextViewText(BAR_IDS[i], sparkline(vals, count));
            }
        } catch (Exception e) {
            rv.setTextViewText(R.id.st_title, "屏幕使用时间");
            rv.setTextViewText(R.id.st_total, "读取失败");
            rv.setTextViewText(R.id.st_legend, "点一下重试");
        }

        Intent refresh = new Intent(context, ScreenTimeWidgetProvider.class);
        refresh.setAction(ACTION_REFRESH);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;
        rv.setOnClickPendingIntent(R.id.st_root, PendingIntent.getBroadcast(context, 0, refresh, flags));
        mgr.updateAppWidget(widgetId, rv);
    }

    /** 用方块字符表示各时段/各天的相对强度，兼容所有 RemoteViews 版本。 */
    private static String sparkline(long[] parts, int count) {
        long max = 1;
        for (int i = 0; i < count; i++) max = Math.max(max, parts[i]);
        String levels = "▁▂▃▄▅▆▇█";
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < count; i++) {
            if (parts[i] <= 0) {
                sb.append('·');
            } else {
                int idx = (int) Math.ceil(parts[i] * 8.0 / max);
                sb.append(levels.charAt(Math.max(0, Math.min(7, idx - 1))));
            }
            if (count == 4 && i < count - 1) sb.append(' ');
        }
        return sb.toString();
    }
}
