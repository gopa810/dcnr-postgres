import os

def get_local_directory():
    '''
    Why we need this function. Why not to use __file__ from other files
    themselves?

    The reason is that if python file is run as main script, then its __file__
    does not include absolute path, only relative path. The absolute path
    is only in imported scripts. Dedicated script just for this purpose
    returns current directory for the script.
    '''
    return os.path.dirname(__file__)