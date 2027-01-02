package com.voiceassistant.app;

import android.content.Intent;
import android.provider.Settings;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import org.json.JSONObject;

/** 供前端读取屏幕使用时间、引导授权、设置桌面组件统计口径。 */
@CapacitorPlugin(name = "UsageStats")
public class UsageStatsPlugin extends Plugin {

    @PluginMethod
    public void isGranted(PluginCall call) {
        call.resolve(new JSObject().put("granted", UsageStatsHelper.isGranted(getContext())));
    }

    @PluginMethod
    public void openSettings(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            try {
                Intent intent = new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS);
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getActivity().startActivity(intent);
                call.resolve();
            } catch (Exception e) {
                call.reject("无法打开使用权限设置: " + e.getMessage());
            }
        });
    }

    @PluginMethod
    public void getUsage(PluginCall call) {
        String range = call.getString("range", UsageStatsHelper.RANGE_DAY);
        try {
            JSONObject json = UsageStatsHelper.query(getContext(), range);
            call.resolve(JSObject.fromJSONObject(json));
        } catch (Exception e) {
            call.reject("读取屏幕使用时间失败: " + e.getMessage());
        }
    }

    @PluginMethod
    public void getWidgetRange(PluginCall call) {
        call.resolve(new JSObject().put("range", UsageStatsHelper.getWidgetRange(getContext())));
    }

    @PluginMethod
    public void setWidgetRange(PluginCall call) {
        String range = call.getString("range", UsageStatsHelper.RANGE_DAY);
        UsageStatsHelper.setWidgetRange(getContext(), range);
        ScreenTimeWidgetProvider.refreshAll(getContext());
        call.resolve(new JSObject().put("range", UsageStatsHelper.getWidgetRange(getContext())));
    }
}
