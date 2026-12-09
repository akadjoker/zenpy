cmake_minimum_required(VERSION 3.16)
project(gui_host LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(ZEN_PLATFORM_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../zen_plataform" CACHE PATH "zen_plataform source directory")
set(PLATFORM_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(PLATFORM_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
add_subdirectory(${ZEN_PLATFORM_DIR} zen_plataform EXCLUDE_FROM_ALL)
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../libzen libzen EXCLUDE_FROM_ALL)

add_executable(gui_host host.cpp)
target_link_libraries(gui_host PRIVATE zen_static zen_2d zen_ui platform)
