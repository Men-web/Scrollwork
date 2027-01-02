package com.voiceassistant.app;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.provider.Settings;
import android.view.View;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONObject;

/** 4x2 桌面组件：条形图显示 Top 3 应用；点主体刷新，点「今日/本周」切换口径并刷新。 */
public class ScreenTimeWidgetProvider extends AppWidgetProvider {
    public static final String ACTION_REFRESH = "com.voiceassistant.app.SCREEN_TIME_REFRESH";
    public static final String ACTION_TOGGLE_RANGE = "com.voiceassistant.app.SCREEN_TIME_TOGGLE_RANGE";

    private static final int[] ROW_IDS = {R.id.st_row1, R.id.st_row2, R.id.st_row3};
    private static final int[] ICON_IDS = {R.id.st_icon1, R.id.st_icon2, R.id.st_icon3};
    private static final int[] NAME_IDS = {R.id.st_name1, R.id.st_name2, R.id.st_name3};
    private static final int[] DUR_IDS = {R.id.st_dur1, R.id.st_dur2, R.id.st_dur3};
    private static final int[] BAR_IDS = {R.id.st_bar1, R.id.st_bar2, R.id.st_bar3};

    @Override
    public void onUpdate(Context context, AppWidgetManager appWidgetManager, int[] appWidgetIds) {
        refreshAll(context);
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent == null ? null : intent.getAction();
        if (ACTION_REFRESH.equals(action)) {
            refreshAll(context);
            return;
        }
        if (ACTION_TOGGLE_RANGE.equals(action)) {
            UsageStatsHelper.setWidgetRange(context,
                UsageStatsHelper.RANGE_WEEK.equals(UsageStatsHelper.getWidgetRange(context))
                    ? UsageStatsHelper.RANGE_DAY : UsageStatsHelper.RANGE_WEEK);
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
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;

        rv.setTextViewText(R.id.st_title, "屏幕时间");
        rv.setTextViewText(R.id.st_range_btn, week ? "本周" : "今日");
        Intent toggle = new Intent(context, ScreenTimeWidgetProvider.class);
        toggle.setAction(ACTION_TOGGLE_RANGE);
        rv.setOnClickPendingIntent(R.id.st_range_btn, PendingIntent.getBroadcast(context, 1, toggle, flags));

        if (!UsageStatsHelper.isGranted(context)) {
            rv.setTextViewText(R.id.st_total, "待授权");
            rv.setTextViewText(R.id.st_legend, "点此开启「使用情况访问权限」");
            rv.setViewVisibility(R.id.st_legend, View.VISIBLE);
            for (int i = 0; i < 3; i++) rv.setViewVisibility(ROW_IDS[i], View.GONE);
            rv.setViewVisibility(R.id.st_range_btn, View.GONE);
            Intent settings = new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS);
            settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            rv.setOnClickPendingIntent(R.id.st_root, PendingIntent.getActivity(context, 0, settings, flags));
            mgr.updateAppWidget(widgetId, rv);
            return;
        }

        rv.setViewVisibility(R.id.st_range_btn, View.VISIBLE);
        rv.setViewVisibility(R.id.st_legend, View.GONE);
        Intent refresh = new Intent(context, ScreenTimeWidgetProvider.class);
        refresh.setAction(ACTION_REFRESH);
        rv.setOnClickPendingIntent(R.id.st_root, PendingIntent.getBroadcast(context, 0, refresh, flags));

        try {
            JSONObject data = UsageStatsHelper.query(context, range);
            JSONArray items = data.getJSONArray("items");
            rv.setTextViewText(R.id.st_total, UsageStatsHelper.formatDuration(data.optLong("total_ms")));
            long maxTotal = items.length() > 0 ? items.getJSONObject(0).optLong("total_ms") : 1;
            if (maxTotal <= 0) maxTotal = 1;

            for (int i = 0; i < 3; i++) {
                if (i >= items.length()) {
                    rv.setViewVisibility(ROW_IDS[i], View.GONE);
                    continue;
                }
                JSONObject it = items.getJSONObject(i);
                String pkg = it.optString("package_name", "");
                String name = it.optString("app_name", pkg);
                long total = it.optLong("total_ms");
                rv.setViewVisibility(ROW_IDS[i], View.VISIBLE);
                Bitmap icon = UsageStatsHelper.appIcon(context, pkg);
                if (icon != null) {
                    rv.setImageViewBitmap(ICON_IDS[i], icon);
                } else {
                    rv.setImageViewResource(ICON_IDS[i], android.R.drawable.sym_def_app_icon);
                }
                rv.setTextViewText(NAME_IDS[i], name);
                rv.setTextViewText(DUR_IDS[i], UsageStatsHelper.formatDuration(total));
                int pct = Math.max(3, (int) Math.round(100.0 * total / maxTotal));
                rv.setProgressBar(BAR_IDS[i], Math.min(100, pct), 100, false);
            }
        } catch (Exception e) {
            rv.setTextViewText(R.id.st_total, "读取失败");
            rv.setTextViewText(R.id.st_legend, "点一下重试");
            rv.setViewVisibility(R.id.st_legend, View.VISIBLE);
        }
        mgr.updateAppWidget(widgetId, rv);
    }
}
