# Boundary tests

Assign T2 at the narrowest level shared by tests that cross the boundary. Use a temporary Git repository, fixed subprocess argv with a timeout, or a server bound to loopback port `0`. Close descriptors, terminate children, and join server threads in teardown.

The pytest session redirects HOME, XDG user directories, and SCBENCH_HOME. Python audit hooks reject writes into the original user directories and fail T1 on process creation or network access, even if the test catches the exception. Child processes inherit the redirected paths. Keep child writes in their test workspace.

Mark real Docker tests T3 and request `skip_if_no_docker`. Keep Docker probes in fixtures so collecting offline tests works with the daemon down.
