cmake_minimum_required(VERSION 3.25)
project(ctags_mcp LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

include(FetchContent)
FetchContent_Declare(
    glaze
    GIT_REPOSITORY https://github.com/stephenberry/glaze.git
    GIT_TAG v8.0.0
    GIT_SHALLOW TRUE
)
# Download only—do not execute Glaze's CMakeLists.txt
FetchContent_GetProperties(glaze)
#if(NOT glaze_POPULATED)
#  FetchContent_Populate(glaze)
#  add_library(glaze_glaze INTERFACE)
#  target_include_directories(glaze_glaze INTERFACE "${glaze_SOURCE_DIR}/include")
#  add_library(glaze::glaze ALIAS glaze_glaze)
#endif()
FetchContent_MakeAvailable(glaze)


add_executable(ctags-mcp mcp/ctags_mcp.cpp)
target_link_libraries(ctags-mcp PRIVATE glaze::glaze)
target_compile_options(ctags-mcp PRIVATE -O3 -march=native -Wall -Wextra)

set_target_properties(ctags-mcp PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_SOURCE_DIR}/bin"
)
