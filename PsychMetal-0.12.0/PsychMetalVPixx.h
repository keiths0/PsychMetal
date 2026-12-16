// PsychMetalVPixx.h: VPixx's PROPixx, through VPixx's own C library, libdpx.
//
// libdpx is VPixx's: a compiled library (libdpx.dylib on a Mac) that comes with
// VPixx Software Tools and inside pypixxlib. PsychMetal does not ship it and does
// not link against it. It is loaded here at run time, when asked for, from the
// first path in the list the front end gives that loads, and stays loaded. With
// none, the PROPixx calls report the library missing and nothing else changes.
//
// The functions used, and their C declarations as pypixxlib's ctypes wrapper
// gives them (VPixx's _libdpx.py; checked against its docstrings' "Low-level C
// definition" lines where they have one):
//     void DPxOpen(void);              void DPxClose(void);
//     int  DPxIsReady(void);           int  DPxIsPropixx(void);
//     int  DPxIsPropixxCtrl(void);     int  DPxIsPPxAwake(void);
//     void DPxSetPPxAwake(void);       void DPxSetPPxSleep(void);
//     int  DPxGetPPxDlpSeqPgrm(void);  void DPxSetPPxDlpSeqPgrm(int program);
//     void DPxUpdateRegCache(void);
// Sequencer programs are register values: RGB 0x00, RB3D 0x10, QUAD4X 0x20,
// RGB240 0x30, RGB180 0x40, QUAD12X 0x50, RGBHBD 0x60, GREY3X 0x90, GREY720 0xA0,
// RGB2 0xB0 (pypixxlib's propixx_sequencer_constants2). VPixx's Datapixx MEX
// numbers the same programs 0, 1, 2, ... (the register value / 16).
//
// Header-only, compiled into the MEX and the Python extension. Not on iOS, where
// a library cannot be loaded from a path.
//
// SPDX-License-Identifier: MIT
#pragma once

#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <string>
#include <type_traits>
#include <vector>

#if defined(__APPLE__)
#include <TargetConditionals.h>
#endif
#if !(defined(TARGET_OS_IPHONE) && TARGET_OS_IPHONE)
#include <dlfcn.h>
#endif

namespace pmvpixx {

struct Status {
    bool library = false;        // libdpx loaded
    bool ready = false;          // a VPixx device answered
    bool propixx = false;        // it is a PROPixx projector
    bool controller = false;     // it is a PROPixx controller
    int awake = -1;              // 1 awake, 0 asleep, -1 unknown
    std::string program;         // the sequencer's program by name; "" unknown
    std::string previous;        // for "set": the program before; "" unknown
    bool woke = false;           // for "set": the projector was asleep and was woken
    std::string message;         // what went wrong, or ""
    std::string path;            // the libdpx that was loaded, or ""
};

struct Program { const char *name; int value; };
inline const std::vector<Program> &programs() {
    static const std::vector<Program> p = {
        {"RGB", 0x00}, {"RB3D", 0x10}, {"QUAD4X", 0x20}, {"RGB240", 0x30}, {"RGB180", 0x40},
        {"QUAD12X", 0x50}, {"RGBHBD", 0x60}, {"GREY3X", 0x90}, {"GREY720", 0xA0}, {"RGB2", 0xB0}};
    return p;
}

inline std::string programName(int value) {
    for (const auto &p : programs())
        if (p.value == value) return p.name;
    char buffer[16];
    std::snprintf(buffer, sizeof buffer, "0x%02X", value & 0xFF);
    return buffer;
}

inline int programValue(const std::string &name) {
    for (const auto &p : programs())
        if (name == p.name) return p.value;
    return -1;
}

struct Library {
    void *handle = nullptr;
    std::string path;
    void (*open)() = nullptr, (*close)() = nullptr, (*setAwake)() = nullptr, (*setSleep)() = nullptr,
        (*update)() = nullptr, (*setProgram)(int) = nullptr;
    int (*isReady)() = nullptr, (*isPropixx)() = nullptr, (*isController)() = nullptr, (*isAwake)() = nullptr,
        (*getProgram)() = nullptr;
};

// Load libdpx from the first candidate that loads and has every function. The
// library stays loaded for the life of the process: it is never unloaded, so a
// second load of the same path (by pypixxlib, say) shares it.
inline Library *library(const std::vector<std::string> &candidates, std::string &why) {
    static Library lib;
    if (lib.handle) return &lib;
#if defined(TARGET_OS_IPHONE) && TARGET_OS_IPHONE
    (void)candidates;
    why = "VPixx's libdpx cannot be loaded on iOS.";
    return nullptr;
#else
    std::string tried;
    for (const std::string &path : candidates) {
        if (path.empty()) continue;
        void *h = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
        if (!h) {
            const char *e = dlerror();
            tried += "\n  " + path + ": " + (e ? e : "could not be loaded");
            continue;
        }
        Library l;
        l.handle = h;
        l.path = path;
        bool ok = true;
        auto find = [&](auto &fn, const char *name) {
            fn = reinterpret_cast<std::remove_reference_t<decltype(fn)>>(dlsym(h, name));
            if (!fn) { ok = false; tried += "\n  " + path + ": has no " + name; }
        };
        find(l.open, "DPxOpen"); find(l.close, "DPxClose"); find(l.isReady, "DPxIsReady");
        find(l.isPropixx, "DPxIsPropixx"); find(l.isController, "DPxIsPropixxCtrl");
        find(l.isAwake, "DPxIsPPxAwake"); find(l.setAwake, "DPxSetPPxAwake"); find(l.setSleep, "DPxSetPPxSleep");
        find(l.getProgram, "DPxGetPPxDlpSeqPgrm"); find(l.setProgram, "DPxSetPPxDlpSeqPgrm");
        find(l.update, "DPxUpdateRegCache");
        if (!ok) { dlclose(h); continue; }
        lib = l;
        return &lib;
    }
    why = "VPixx's libdpx was not found: install VPixx Software Tools, or set PSYCHMETAL_LIBDPX to its path.";
    if (!tried.empty()) why += " Tried:" + tried;
    return nullptr;
#endif
}

// action "status", "wake", "sleep" or "set" (to program, waking the projector if it
// sleeps). Opens the connection, does the action, reads the state and closes it.
// Never throws for the device: what went wrong is in message.
inline Status run(const std::string &action, const std::string &program, std::vector<std::string> candidates) {
    static std::mutex one;              // one conversation with the device at a time
    std::lock_guard<std::mutex> hold(one);
    Status s;
    if (const char *env = std::getenv("PSYCHMETAL_LIBDPX")) candidates.insert(candidates.begin(), env);
    Library *lib = library(candidates, s.message);
    if (!lib) return s;
    s.library = true;
    s.path = lib->path;
    if (action != "status" && action != "wake" && action != "sleep" && action != "set") {
        s.message = "unknown action " + action + ".";
        return s;
    }
    int value = -1;
    if (action == "set") {
        value = programValue(program);
        if (value < 0) { s.message = "unknown sequencer program " + program + "."; return s; }
    }
    lib->open();
    s.ready = lib->isReady() != 0;
    if (!s.ready) {
        s.message = "No VPixx device answered: is it switched on and connected by USB?";
    } else {
        s.propixx = lib->isPropixx() != 0;
        s.controller = lib->isController() != 0;
        if (!(s.propixx || s.controller)) {
            s.message = "A VPixx device answered, but it is neither a PROPixx nor its controller.";
        } else {
            if (action == "wake") {
                lib->setAwake();
                lib->update();
            } else if (action == "sleep") {
                lib->setSleep();
                lib->update();
            } else if (action == "set") {
                s.previous = programName(lib->getProgram());
                s.woke = lib->isAwake() == 0;
                if (s.woke) lib->setAwake();
                lib->setProgram(value);
                lib->update();
            }
            s.awake = lib->isAwake() != 0 ? 1 : 0;
            s.program = programName(lib->getProgram());
            if (action == "set" && s.program != program)
                s.message = "it reports " + s.program + " after being set to " + program + ".";
            else if (action == "wake" && s.awake != 1)
                s.message = "it still reports itself asleep.";
            else if (action == "sleep" && s.awake != 0)
                s.message = "it still reports itself awake.";
        }
    }
    lib->close();
    return s;
}

}  // namespace pmvpixx
