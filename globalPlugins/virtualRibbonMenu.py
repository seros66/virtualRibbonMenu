# -*- coding: utf-8 -*-
# [PATCH-019] Safe Dynamic-Binding Virtual Ribbon List Navigation Plugin for NVDA

import globalPluginHandler
import api
import ui
import controlTypes
from scriptHandler import script


BROWSER_APPS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "iexplore"}

INTERACTIVE_ROLES = {
    controlTypes.Role.BUTTON,
    controlTypes.Role.MENUBUTTON,
    controlTypes.Role.SPLITBUTTON,
    controlTypes.Role.TOGGLEBUTTON,
    controlTypes.Role.CHECKBOX,
    controlTypes.Role.RADIOBUTTON,
    controlTypes.Role.MENUITEM,
    controlTypes.Role.COMBOBOX,
    controlTypes.Role.EDITABLETEXT,
    controlTypes.Role.LISTITEM,
}


def _get_role(obj):
    try:
        return obj.role
    except Exception:
        return None


def _get_name(obj):
    try:
        n = obj.name
        return n.strip() if n else ""
    except Exception:
        return ""


def _is_browser_or_browse_mode(obj):
    if not obj:
        return False
    try:
        if getattr(obj, "treeInterceptor", None) is not None:
            return True
    except Exception:
        pass
    try:
        app = obj.appModule
        if app and (app.appName or "").lower() in BROWSER_APPS:
            return True
    except Exception:
        pass
    return False


def _is_native_ribbon_tab(obj):
    if not obj or _is_browser_or_browse_mode(obj):
        return False
    if _get_role(obj) != controlTypes.Role.TAB:
        return False
    cur = obj.parent
    depth = 0
    while cur and depth < 7:
        cls = ""
        try:
            cls = (cur.windowClassName or "").lower()
        except Exception:
            pass
        if "netuihwnd" in cls or "msocommandbar" in cls:
            return True
        cur = cur.parent
        depth += 1
    return False


def _find_native_ribbon_root(obj):
    if not obj or _is_browser_or_browse_mode(obj):
        return None
    cur = obj
    best = None
    depth = 0
    while cur and depth < 9:
        cls = ""
        try:
            cls = (cur.windowClassName or "").lower()
        except Exception:
            pass
        if "netuihwnd" in cls or "msocommandbar" in cls:
            best = cur
        cur = cur.parent
        depth += 1
    return best


def _collect_interactive_items(node, out_list, depth=0):
    if not node or depth > 7:
        return
    try:
        children = node.children
    except Exception:
        children = []
    for child in children:
        role = _get_role(child)
        name = _get_name(child)
        states = set()
        try:
            states = child.states
        except Exception:
            pass
        if controlTypes.State.INVISIBLE in states or controlTypes.State.OFFSCREEN in states:
            continue
        if role in INTERACTIVE_ROLES and name:
            out_list.append(child)
        else:
            _collect_interactive_items(child, out_list, depth + 1)


def _extract_groups_from_ribbon(ribbon_root, active_tab_name):
    groups = []
    if not ribbon_root:
        return groups

    def walk(node, depth=0):
        if not node or depth > 7:
            return
        role = _get_role(node)
        name = _get_name(node)
        if role in (controlTypes.Role.GROUPING, controlTypes.Role.TOOLBAR, controlTypes.Role.PANE) and name:
            if name != active_tab_name and "ribbon" not in name.lower():
                items = []
                _collect_interactive_items(node, items, 0)
                if items:
                    groups.append((name, items))
                    return
        try:
            children = node.children
        except Exception:
            children = []
        for ch in children:
            walk(ch, depth + 1)

    walk(ribbon_root, 0)
    return groups


class GlobalPlugin(globalPluginHandler.GlobalPlugin):

    def __init__(self):
        super(GlobalPlugin, self).__init__()
        self._active = False
        self._level = 0
        self._groups = []
        self._group_idx = 0
        self._item_idx = 0
        self._tab_bound = False

    def _bind_tab_entry(self):
        if not self._tab_bound:
            self.bindGesture("kb:downArrow", "enterRibbonList")
            self._tab_bound = True

    def _bind_active_navigation(self):
        self.clearGestureBindings()
        self._tab_bound = False
        self.bindGestures({
            "kb:downArrow": "navDown",
            "kb:upArrow": "navUp",
            "kb:rightArrow": "navRight",
            "kb:leftArrow": "navLeft",
            "kb:enter": "navEnter",
            "kb:escape": "navEscape",
        })

    def _unbind_all(self):
        self.clearGestureBindings()
        self._tab_bound = False
        self._active = False
        self._level = 0
        self._groups = []
        self._group_idx = 0
        self._item_idx = 0

    def event_gainFocus(self, obj, nextHandler):
        if _is_browser_or_browse_mode(obj):
            if self._active or self._tab_bound:
                self._unbind_all()
            nextHandler()
            return

        if self._active:
            if not _find_native_ribbon_root(obj):
                self._unbind_all()
        else:
            if _is_native_ribbon_tab(obj):
                self._bind_tab_entry()
            elif self._tab_bound:
                self._unbind_all()

        nextHandler()

    def _speak_current_group(self):
        if not self._groups:
            return
        g_name, items = self._groups[self._group_idx]
        total = len(self._groups)
        idx = self._group_idx + 1
        ui.message(f"گروه {g_name}، {len(items)} مورد ({idx} از {total})")

    def _speak_current_item(self):
        if not self._groups:
            return
        _, items = self._groups[self._group_idx]
        if not items:
            return
        item = items[self._item_idx]
        name = _get_name(item)
        role_label = ""
        try:
            role_label = item.role.displayString
        except Exception:
            pass
        states_txt = ""
        try:
            if controlTypes.State.UNAVAILABLE in item.states:
                states_txt = " غیرفعال"
            elif controlTypes.State.CHECKED in item.states or controlTypes.State.PRESSED in item.states:
                states_txt = " انتخاب‌شده"
        except Exception:
            pass
        total = len(items)
        idx = self._item_idx + 1
        ui.message(f"{name} {role_label}{states_txt} ({idx} از {total})")

    def script_enterRibbonList(self, gesture):
        focus = api.getFocusObject()
        if not _is_native_ribbon_tab(focus):
            self._unbind_all()
            gesture.send()
            return
        try:
            focus.doAction()
        except Exception:
            pass
        root = _find_native_ribbon_root(focus)
        tab_name = _get_name(focus)
        groups = _extract_groups_from_ribbon(root, tab_name)
        if groups:
            self._active = True
            self._level = 0
            self._groups = groups
            self._group_idx = 0
            self._item_idx = 0
            self._bind_active_navigation()
            self._speak_current_group()
        else:
            self._unbind_all()
            gesture.send()

    def script_navDown(self, gesture):
        if not self._active:
            self._unbind_all()
            gesture.send()
            return
        if self._level == 0:
            self._group_idx = (self._group_idx + 1) % len(self._groups)
            self._speak_current_group()
        else:
            _, items = self._groups[self._group_idx]
            if items:
                self._item_idx = (self._item_idx + 1) % len(items)
                self._speak_current_item()

    def script_navUp(self, gesture):
        if not self._active:
            self._unbind_all()
            gesture.send()
            return
        if self._level == 0:
            self._group_idx = (self._group_idx - 1) % len(self._groups)
            self._speak_current_group()
        else:
            _, items = self._groups[self._group_idx]
            if items:
                self._item_idx = (self._item_idx - 1) % len(items)
                self._speak_current_item()

    def script_navRight(self, gesture):
        if not self._active:
            self._unbind_all()
            gesture.send()
            return
        if self._level == 0:
            _, items = self._groups[self._group_idx]
            if items:
                self._level = 1
                self._item_idx = 0
                ui.message("باز شد")
                self._speak_current_item()
            else:
                ui.message("این گروه خالی است")
        else:
            self._speak_current_item()

    def script_navLeft(self, gesture):
        if not self._active:
            self._unbind_all()
            gesture.send()
            return
        if self._level == 1:
            self._level = 0
            self._item_idx = 0
            ui.message("بازگشت به لیست گروه‌ها")
            self._speak_current_group()
        else:
            self._unbind_all()
            ui.message("خروج از لیست ریبون")
            gesture.send()

    def script_navEnter(self, gesture):
        if not self._active:
            self._unbind_all()
            gesture.send()
            return
        if self._level == 0:
            _, items = self._groups[self._group_idx]
            if items:
                self._level = 1
                self._item_idx = 0
                ui.message("باز شد")
                self._speak_current_item()
        else:
            _, items = self._groups[self._group_idx]
            if items:
                target = items[self._item_idx]
                self._unbind_all()
                try:
                    target.setFocus()
                    target.doAction()
                except Exception:
                    try:
                        api.setNavigatorObject(target)
                        target.doAction()
                    except Exception:
                        ui.message("امکان اجرای این گزینه وجود ندارد")

    def script_navEscape(self, gesture):
        self._unbind_all()
        ui.message("لیست مجازی ریبون بسته شد")
        gesture.send()
