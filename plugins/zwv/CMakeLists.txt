# zwv.so: the `zwv` module of zenpy (zen_plugin.h), a thin layer over zenWebView's C API (zwv/zwv.h). It is loaded by `import zwv`
# from the working folder or a search path (-I); the zen executable exports the VM's symbols (-rdynamic) and libzwv.so is found
# through the rpath.
set(ZWV_DIR "" CACHE PATH "zenWebView checkout (include/zwv/zwv.h)")
set(ZWV_LIBRARY "" CACHE FILEPATH "libzwv.so (zenWebView built with -DZWV_C_API_SHARED=ON)")
if(NOT EXISTS "${ZWV_DIR}/include/zwv/zwv.h" OR NOT EXISTS "${ZWV_LIBRARY}")
    message(FATAL_ERROR "ZEN_PLUGIN_ZWV needs ZWV_DIR (with include/zwv/zwv.h) and ZWV_LIBRARY (libzwv.so)")
endif()
add_library(zwv_plugin MODULE zwv_module.cpp)
get_filename_component(ZWV_LIBRARY_DIR "${ZWV_LIBRARY}" DIRECTORY)
set_target_properties(zwv_plugin PROPERTIES OUTPUT_NAME zwv PREFIX "" LIBRARY_OUTPUT_DIRECTORY ${ZEN_BIN_DIR}
    CXX_VISIBILITY_PRESET hidden BUILD_RPATH "${ZWV_LIBRARY_DIR}")
# the VM's headers and the definitions its Value layout depends on, not its code (the executable has it)
target_include_directories(zwv_plugin PRIVATE $<TARGET_PROPERTY:zen_static,INTERFACE_INCLUDE_DIRECTORIES> "${ZWV_DIR}/include")
target_compile_definitions(zwv_plugin PRIVATE $<TARGET_PROPERTY:zen_static,INTERFACE_COMPILE_DEFINITIONS>)
target_link_libraries(zwv_plugin PRIVATE "${ZWV_LIBRARY}")
